import base64
from datetime import datetime
import mimetypes
from email.message import EmailMessage
from click import Path
import os.path
from pathlib import Path
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError


# Escopos de acesso/ExtractEmais.py
# No seu script, altere para:
SCOPES = [
    'https://www.googleapis.com/auth/gmail.readonly',   # Ler emails
    'https://www.googleapis.com/auth/gmail.send',       # Enviar/responder emails
    'https://www.googleapis.com/auth/gmail.modify',     # Marcar como lido, mover, etc.
]

# Definição dos caminhos para o token e as credenciais.
#  O token é gerado após a autenticação e salvo para uso futuro.
PATH_BASE = Path.cwd() # diretório base do projeto (ajuste se necessário)
print(f"Diretório de trabalho: {PATH_BASE}")
TOKEN = PATH_BASE / "token.json"  # arquivo onde o token de acesso será salvo
CREDENTIAL = PATH_BASE / "credential.json"


# diretório onde os anexos serão gravados. fica dentro de `data/attachments`.
# garantimos que a hierarquia exista no momento da importação/executação.
DOWNLOAD_DIR = PATH_BASE / "data"
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

# estrutura de dados geral dentro do diretório de trabalho
PROCESSED_IDS_PATH = PATH_BASE / "data"
def get_gmail_service():
    """Autentica e retorna o serviço da Gmail API."""
    creds = None

    # Carrega token existente, se houver
    if os.path.exists(TOKEN):
        creds = Credentials.from_authorized_user_file(TOKEN, SCOPES)

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())

    # Se não há credenciais válidas, faz login
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIAL):
                print(f"Erro: arquivo de credenciais não encontrado: {CREDENTIAL}")
                return None
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIAL, SCOPES)
            creds = flow.run_local_server(port=8080, access_type="offline", prompt="consent")

        # Salva o token para a próxima execução
        with open(TOKEN, "w") as token:
            token.write(creds.to_json())

    try:
        # Testa a autenticação listando as labels
        service = build("gmail", "v1", credentials=creds)
        service.users().labels().list(userId="me").execute()
        print("Autenticação bem-sucedida!")
        return service
    except HttpError as error:
        print(f"Falha ao autenticar o serviço do Gmail: {error}")
        return None

def send_email(service, to=None, subject=None, body=None, file_path=None):
    """Envia um email usando a Gmail API."""

    if file_path is None:

        # 1. Define o diretório onde os logs estão
        log_dir = Path("logs") 

        # 2. Procura por arquivos que sigam o padrão
        # O "*" substitui o timestamp que muda a cada execução
        if file_path is None:
         # 1. Define o diretório onde os logs estão
            log_dir = Path("/home/priscila/Documentos/Profissional/hu/pinrouter/logs") 

        # 2. Procura por arquivos que sigam o padrão
        arquivos_encontrados = list(log_dir.glob("jobs_validation_log_*.txt"))

        if arquivos_encontrados:
            # Ordena os arquivos pela data de modificação (do mais novo para o mais antigo)
            arquivos_encontrados.sort(key=os.path.getmtime, reverse=True) 
            file_path = str(arquivos_encontrados[0])
            
            print(f"Arquivo mais recente selecionado: {file_path}")
        else:
            print("Nenhum arquivo de log de 'jobs' foi encontrado.")
            file_path = None            
        
    if to is None:
        to='priscila.dejesus@gmail.com'

    if subject is None:
        subject='Teste de envio de email com anexo'

    if body is None:
        body='Prezados,\n\n Encaminhamos em anexo o relatório gerado pelo nosso validador para a planilha de pedidos, indicando as inconsistências encontradas e a identificação do pedido.\n\n Ficamos à disposição para esclarecimentos.\n\n Atenciosamente,\n Equipe UEM.'

    print(f"Enviando email para {to} com assunto '{subject}' e corpo '{body}' com anexo '{file_path}'")
    
    try:
        # Estrutura do email
        message = EmailMessage()
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        
        # Anexa o arquivo, se fornecido
        if file_path:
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



if __name__ == "__main__":
    
    service = get_gmail_service()
    if service:
        send_email(service, to="priscila.dejesus@gmail.com", subject="esse é o teste ")
