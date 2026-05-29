import base64
import json
import os.path
import time
import mimetypes
import subprocess
from argparse import ArgumentParser, ArgumentDefaultsHelpFormatter
from pathlib import Path
from email.message import EmailMessage
from datetime import datetime

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# Escopos de acesso
SCOPES = [
    'https://www.googleapis.com/auth/gmail.readonly',   # Ler emails
    'https://www.googleapis.com/auth/gmail.send',       # Enviar/responder emails
    'https://www.googleapis.com/auth/gmail.modify',     # Marcar como lido, mover, etc.
]

PATH_BASE = Path.cwd()
TOKEN = PATH_BASE / "token.json"
CREDENTIAL = PATH_BASE / "credential.json"

DOWNLOAD_DIR = PATH_BASE / "data"
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_IDS_PATH = DOWNLOAD_DIR / "processed_ids.json"

def get_gmail_service():
    """Autentica e retorna o serviço da Gmail API."""
    creds = None

    if os.path.exists(TOKEN):
        creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIAL):
                print(f"Erro: arquivo de credenciais não encontrado: {CREDENTIAL}")
                return None
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIAL), SCOPES)
            creds = flow.run_local_server(port=8080)

        with open(TOKEN, "w") as token_file:
            token_file.write(creds.to_json())

    try:
        service = build("gmail", "v1", credentials=creds)
        service.users().labels().list(userId="me").execute()
        print("Autenticação bem-sucedida!")
        return service
    except HttpError as error:
        print(f"Falha ao autenticar o serviço do Gmail: {error}")
        return None

def _build_query(days_back, has_attachments, from_email, file_format, subject=None):
    """Constrói a query de busca para a Gmail API."""
    if days_back is not None and days_back < 0:
        print("Aviso: 'days_back' não pode ser negativo. Ignorando este filtro.")
        days_back = None

    query_parts = ["in:inbox"]

    if days_back is not None:
        query_parts.append(f"newer_than:{days_back}d")

    if has_attachments == 'True' or has_attachments is True:
        query_parts.append("has:attachment")
    elif has_attachments == 'False' or has_attachments is False:
        query_parts.append("-has:attachment")

    if from_email:
        query_parts.append(f"from:{from_email}")

    if file_format:
        query_parts.append(f"fileformat:{file_format}")

    if subject:
        query_parts.append(f"subject:({subject})")

    return " ".join(query_parts)

def _paginate_results(service, query, max_results=None):
    """Gerencia a paginação dos resultados da Gmail API."""
    if max_results is not None and max_results <= 0:
        print("Aviso: 'max_results' deve ser um número positivo. Ignorando este filtro.")
        max_results = None  
        
    all_ids = []
    page_token = None
    page_size = 500

    if max_results is not None and max_results < page_size:
        page_size = max_results

    while True:
        try:
            results = service.users().messages().list(
                userId='me',
                q=query,
                maxResults=page_size,
                pageToken=page_token
            ).execute()
        except HttpError as error:
            print(f"Erro na chamada da API: {error}")
            break

        messages = results.get('messages', [])
        if messages:
            ids = [msg['id'] for msg in messages]
            all_ids.extend(ids)

        if max_results is not None and len(all_ids) >= max_results:
            return all_ids[:max_results]

        page_token = results.get('nextPageToken')
        if not page_token:
            break
        
    return all_ids

def _download_attachments(service, message_id):
    """Baixa todos os anexos de uma mensagem específica do Gmail."""
    downloaded_files = []
    download_dir = DOWNLOAD_DIR / "attachments"
    download_dir.mkdir(parents=True, exist_ok=True)
    
    try:
        message = service.users().messages().get(userId='me', id=message_id, format='full').execute()
        
        def _process_parts(parts):
            nonlocal downloaded_files
            if not parts:
                return
            
            for part in parts:
                if 'filename' in part and part['filename']:
                    filename = part['filename']
                    safe_filename = filename.replace('/', '_').replace('\\', '_')
                    filepath = download_dir / safe_filename
                    
                    # Evita sobrescrever arquivos
                    if filepath.exists():
                        base, ext = os.path.splitext(safe_filename)
                        counter = 1
                        while filepath.exists():
                            filepath = download_dir / f"{base}_{counter}{ext}"
                            counter += 1
                    
                    if 'body' in part and 'attachmentId' in part['body']:
                        attachment_id = part['body']['attachmentId']
                        try:
                            attachment = service.users().messages().attachments().get(
                                userId='me', messageId=message_id, id=attachment_id
                            ).execute()
                            
                            file_data = base64.urlsafe_b64decode(attachment['data'])
                            with open(filepath, 'wb') as f:
                                f.write(file_data)
                            
                            print(f" Anexo salvo: {filepath}")
                            downloaded_files.append(str(filepath))
                        except HttpError as e:
                            print(f"  Erro ao baixar anexo {filename}: {e}")
                
                if 'parts' in part:
                    _process_parts(part['parts'])
        
        if 'payload' in message:
            payload = message['payload']
            if 'filename' in payload and payload['filename']:
                _process_parts([payload])
            elif 'parts' in payload:
                _process_parts(payload['parts'])
        
        return downloaded_files
    except Exception as error:
        print(f"Erro inesperado ao processar mensagem {message_id}: {error}")
        return []

def save_processed_ids(processed_ids):
    """Salva os IDs processados em um arquivo JSON."""
    print(f"Salvando IDs processados em {PROCESSED_IDS_PATH}")
    with open(PROCESSED_IDS_PATH, 'w') as f:
        json.dump(list(processed_ids), f, indent=2)

def downloadEmails(service, max_results=None, days_back=1, has_attachments='True', from_email=None, subject=None, file_format='json'):     
    """Busca emails e faz o download de seus anexos baseado nos argumentos."""
    print("\n Buscando IDs de e-mails com os filtros aplicados...")
    
    query = _build_query(days_back, has_attachments, from_email, file_format, subject)
    print(f"Query de busca: {query}")

    ids = _paginate_results(service, query, max_results)
    print(f"\n Foram encontrados {len(ids)} e-mails com os filtros aplicados.")

    if not ids:
        print("Nenhum ID encontrado com os filtros atuais.")
        return False

    print("\n Baixando anexos...")
    all_downloaded = []

    for i, msg_id in enumerate(ids, 1):
        print(f"\nProcessando e-mail {i}/{len(ids)} (ID: {msg_id})")
        downloaded = _download_attachments(service, msg_id)
        all_downloaded.extend(downloaded)
        if i < len(ids):
            time.sleep(0.5)

    print(f"\n Total de anexos baixados: {len(all_downloaded)}")
    save_processed_ids(ids)
    return True

def validator():
    """Executa o script validador externo."""
    print("\n Executando o validador...")
    comando = "cd ~/Documentos/Profissional/hu/pinrouter && /home/priscila/Documentos/Profissional/hu/pinrouter/.venv/bin/python3 -m pinrouter.utils.validators -t None -j /home/priscila/Documentos/Profissional/testes/api-gmail/data/attachments/pedidos_ageuni.json"
    
    processo = subprocess.Popen(
        comando,
        shell=True,
        executable='/bin/bash',
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )
    
    for linha in processo.stdout:
        print(linha, end='')
    
    processo.wait()
    if processo.returncode != 0:
        print(f"\nErro no Validador! Código: {processo.returncode}")
    else:
        print("\n Validação concluída com sucesso!")

def sendEmail(service, to_email=None, subject=None, body=None, file_path=None):
    """Envia um email com o relatório de logs usando a Gmail API."""
    if file_path is None:
        log_dir = Path("/home/priscila/Documentos/Profissional/hu/pinrouter/logs") 
        arquivos_encontrados = list(log_dir.glob("jobs_validation_log_*.txt"))

        if arquivos_encontrados:
            # Ordena modificação do mais novo para o mais antigo
            arquivos_encontrados.sort(key=lambda x: x.stat().st_mtime, reverse=True) 
            file_path = str(arquivos_encontrados[0])
            print(f"Arquivo de log mais recente selecionado: {file_path}")
        else:
            print("Nenhum arquivo de log de 'jobs' foi encontrado.")
            file_path = None            
        
    # if to_email is None:
    #     to = args.to_email

    if subject is None:
        subject = f'Log de validação dos dados do dia {datetime.now().strftime("%d-%m-%Y")}'

    if body is None:
        body = ('Prezados,\n\nEncaminhamos em anexo o relatório gerado pelo nosso validador para a planilha de pedidos, '
                'indicando as inconsistências encontradas e a identificação do pedido.\n\n'
                'Ficamos à disposição para esclarecimentos.\n\nAtenciosamente,\nEquipe UEM.')

    print(f"Enviando email para {to_email}...")
    
    try:
        message = EmailMessage()
        message["To"] = to_email
        message["Subject"] = subject
        message.set_content(body)
        
        if file_path and os.path.exists(file_path):
            ctype, encoding = mimetypes.guess_type(file_path)
            if ctype is None or encoding is not None:
                ctype = "application/octet-stream"
            maintype, subtype = ctype.split("/", 1)

            with open(file_path, "rb") as f:
                message.add_attachment(f.read(), maintype=maintype, subtype=subtype, filename=os.path.basename(file_path))

        raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
        send_message = {"raw": raw_message}

        service.users().messages().send(userId="me", body=send_message).execute()
        print("Email enviado com sucesso!")
    except HttpError as error:
        print(f"Falha ao enviar email: {error}")

def main():
    parser = ArgumentParser(
        description='Extrai os anexos dos e-mails da caixa de entrada do Gmail e os salva em um diretório.',
        formatter_class=ArgumentDefaultsHelpFormatter
    )
    parser.add_argument('--max_results', type=int, default=None, help='Número máximo de e-mails')
    parser.add_argument('--days_back', type=int, default=1, help='Número de dias anteriores para buscar e-mails')
    parser.add_argument('--has_attachments', choices=['True', 'False'], default='True', help='Filtrar por anexos')
    parser.add_argument('--from_email', type=str, default='priscila.dejesus@gmail.com', help='E-mail do remetente para filtrar')
    parser.add_argument('--filter_subject', type=str, default=None, help='Assunto para filtrar os e-mails')
    parser.add_argument('--format', type=str, default='json', help='Extensão filtrada no anexo (ex: json, csv)')
    
    parser.add_argument('--to_email', type=str, default='priscila.dejesus@gmail.com', help='E-mail dos destinatários')
    parser.add_argument('--to_email_subject', type=str, default=None, help='Assunto do email')
    parser.add_argument('--body', type=str, default=None, help='Corpo do email')
    parser.add_argument('--file_path', type=str, default=None, help='Caminho do arquivo a ser anexado no email')

    args = parser.parse_args()

    service = get_gmail_service()
    
    if service:
        encontrou_emails = downloadEmails(service, max_results=args.max_results, 
                                          days_back=args.days_back, 
                                          has_attachments=args.has_attachments, 
                                          from_email=args.from_email, 
                                          file_format=args.format, 
                                          subject=args.filter_subject)

        if encontrou_emails:
            validator()
            sendEmail(service, to_email=args.to_email, subject=args.to_email_subject, body=args.body, file_path=args.file_path)
        else:
            print("\n Fluxo encerrado. Não foram encontrados e-mails com os critérios especificados. Validador e Envio de e-mail foram cancelados.")
        
if __name__ == "__main__":
    main()