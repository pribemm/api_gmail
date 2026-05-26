# Gmail Automation em Python

Este repositório contém scripts Python para trabalhar com a API do Gmail:

- `sendEmails.py`: autentica no Gmail e envia um e-mail com anexo.
- `downloadEmails.py`: autentica no Gmail, busca e-mails da caixa de entrada e baixa anexos.

> Os arquivos de credenciais e o token de autenticação ficam na pasta `api-gmail/`.

## Estrutura

- `sendEmails.py` — envia e-mail. Ele procura o log mais recente no diretório configurado e anexa esse arquivo.
- `downloadEmails.py` — busca mensagens no Gmail usando filtros e salva anexos em `api-gmail/data/attachments`.
- `api-gmail/credential.json` — credenciais do OAuth 2.0 fornecidas pelo Google Cloud.
- `api-gmail/token.json` — token gerado após a primeira autenticação.

## Pré-requisitos

1. Python 3.10+ ou compatível.
2. Um ambiente virtual Python (recomendado).
3. Biblioteca Google API Client e dependências:

```bash
pip install google-auth google-auth-oauthlib google-api-python-client click
```

## Configuração

1. Coloque o arquivo `credential.json` do projeto Google Cloud em `api-gmail/credential.json`.
2. Execute um script para gerar o token inicial (`api-gmail/token.json`).

## Uso

### Enviar e-mail com anexo

```bash
python sendEmails.py
```

O script tentará enviar um e-mail para `priscila.dejesus@gmail.com` com o assunto e corpo padrão. 
Se encontrar arquivos de log no diretório configurado, ele manda o arquivo mais recente como anexo.

### Baixar anexos do Gmail

```bash
python downloadEmails.py --days_back 1 --has_attachments True --from_email remetente@example.com --format pdf
```

Opções principais:

- `--max_results`: número máximo de e-mails a processar.
- `--days_back`: busca mensagens dos últimos X dias.
- `--has_attachments`: `True` para apenas e-mails com anexos, `False` para sem anexos.
- `--from_email`: filtra por remetente.
- `--format`: filtra por extensão de arquivo no anexo.

Os anexos baixados serão salvos em `api-gmail/data/attachments`.

## Observações

- O primeiro acesso abre uma janela do navegador para autenticação Google.
- Após autenticação, o token é salvo em `api-gmail/token.json` para reutilização.
- Ajuste os caminhos e destinatários diretamente nos scripts conforme necessário.
