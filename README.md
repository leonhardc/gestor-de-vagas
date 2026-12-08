# Gestor de Vagas

O Gestor de Vagas, também chamado de VagaFlow na interface, é uma aplicação web
para organizar oportunidades de emprego e acompanhar candidaturas em um só lugar.
Ela permite registrar empresas e vagas encontradas durante a busca e acompanhar
o andamento de cada candidatura.

## Funcionalidades

- Cadastro de empresas e cadastro, edição e consulta de detalhes de vagas.
- Busca por cargo ou empresa e filtros por modelo de trabalho e tipo de emprego.
- Salvamento de vagas cadastradas e externas em abas separadas no menu **Vagas salvas**.
- Registro de candidaturas com status **pendente**, **aprovado** ou
  **rejeitado**, além de notas editáveis.
- Perfil profissional com biografia, escolaridade, links, habilidades, idiomas,
  experiências e formações. Os campos de habilidades e idiomas oferecem
  sugestões, mas também aceitam nomes personalizados.
- Configurações de dados da conta, senha e aparência, com temas claro, escuro
  ou conforme o dispositivo.
- Notificações no ícone de sino para cadastros e atualizações de empresas,
  vagas, candidaturas e perfil profissional, além de vagas salvas. A lista
  permite marcar todas como lidas.
- Lembretes a cada dois dias na aplicação, com envio opcional ao Telegram.
- Exploração da API pública do Radar de Empregos, com filtros e links para
  LinkedIn, Google Jobs, Indeed e Glassdoor.
- Upload de currículo em PDF, DOCX ou TXT e adaptação ao texto de uma vaga usando
  um modelo DeepSeek executado localmente pelo Ollama.

**Explorar vagas** consulta a API pública do [Radar de Empregos](https://radardeempregos.com/docs),
um índice de anúncios brasileiros sem autenticação. A lista inclui apenas
anúncios classificados pelo Radar na categoria tecnologia; outras categorias,
inclusive dados/BI, não são incluídas. A busca oferece filtros por cargo, cidade,
UF, modalidade, vínculo e senioridade; cada resultado mantém o link para o
anúncio original. A API recomenda no máximo duas consultas por
segundo e informa o tempo de cache, respeitado pela aplicação. Salário ausente
é exibido como não informado. Os links para LinkedIn, Google Jobs, Indeed e
Glassdoor abrem resultados diretamente nos respectivos sites e não aplicam o
filtro de categoria do Radar. O VagaFlow não
envia candidaturas. As candidaturas às vagas cadastradas na própria conta
continuam sendo registros manuais. Cada usuário pode registrar uma candidatura
por vaga. As vagas externas salvas conservam uma cópia dos dados exibidos no
momento do salvamento e um link para o anúncio original, que pode deixar de
estar disponível.
As notificações são geradas quando esses registros são salvos pelo Django;
atualizações diretas no banco ou operações em lote não geram eventos. O sino
é atualizado ao carregar ou atualizar uma página.

## Tecnologias

- **Python 3.12 ou superior** e **Django 6.1**.
- **PostgreSQL**, com `psycopg2-binary` para a conexão.
- **HTML, CSS, JavaScript e Bootstrap 5** na interface.
- **django-crispy-forms** e **crispy-bootstrap5** nos formulários.
- **python-decouple** para configuração por variáveis de ambiente.
- **Docker Compose** opcional para executar o PostgreSQL.

As versões das dependências Python estão em [requirements.txt](requirements.txt).

## Como executar

### Pré-requisitos

- Python 3.12 ou superior e `pip`.
- PostgreSQL acessível ou Docker com Docker Compose.
- Git para clonar o repositório.

### 1. Clone o projeto e instale as dependências

```bash
git clone https://github.com/leonhardc/gestor-de-vagas.git
cd gestor-de-vagas
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
```

No Windows, ative o ambiente virtual com `venv\Scripts\activate` em vez de
`source venv/bin/activate`.

### 2. Configure o ambiente

Crie um arquivo `.env` na raiz do projeto:

```dotenv
SECRET_KEY=COLE_A_CHAVE_GERADA_AQUI
DEBUG=True
DB_NAME=gestor_vagas
DB_USER=gestor_vagas
DB_PASSWORD=DEFINA_UMA_SENHA_LOCAL
DB_HOST=127.0.0.1
DB_PORT=5432
```

Gere uma chave para `SECRET_KEY` com o comando abaixo e substitua o marcador no
arquivo:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Defina uma senha para o banco e use os mesmos valores de nome, usuário e senha
na configuração do PostgreSQL. Não publique o arquivo `.env` nem compartilhe
suas credenciais. A configuração acima é para desenvolvimento local; não use
`DEBUG=True` em produção.

### 3. Inicie o banco de dados

Com Docker Compose, execute na raiz do projeto:

```bash
docker compose up -d db
```

O Compose usa `DB_NAME`, `DB_USER` e `DB_PASSWORD` do `.env`, expõe o
PostgreSQL na porta 5432 e mantém os dados em um volume. Se preferir uma
instalação local do PostgreSQL, crie o banco e o usuário correspondentes ao
`.env` e garanta que o usuário tenha acesso ao banco. Para executar os testes,
ele também precisa ter permissão para criar um banco de teste.

### 4. Prepare e execute a aplicação

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Acesse <http://127.0.0.1:8000/>.

**Acesso inicial:** atualmente, o formulário de login da aplicação valida as
credenciais, mas não inicia a sessão. Para usar a aplicação, entre primeiro em
<http://127.0.0.1:8000/admin/> com o superusuário criado acima e depois acesse a
página inicial. Em **Minha conta**, salve o perfil profissional para criar o
perfil associado ao usuário antes de cadastrar empresas ou vagas.

### Como usar

1. Em **Minha conta**, complete e salve seu perfil profissional.
2. Cadastre uma empresa e, em seguida, uma vaga vinculada a ela.
3. Na página inicial ou em **Explorar vagas**, busque, filtre, salve e consulte
   os detalhes das suas vagas.
4. Registre uma candidatura pelos detalhes da vaga ou em **Minhas
   candidaturas**. Nessa página, acompanhe o status e edite as notas.
5. Em **Configurações**, altere seus dados, senha ou tema.
6. Em **Minha conta**, envie seu currículo (até 5 MB). Nos detalhes de uma vaga,
   use **Adaptar currículo com IA local** para gerar uma versão alinhada aos
   requisitos. Revise o texto gerado antes de usá-lo; ele não é salvo
   automaticamente.

### Ollama e adaptação de currículo

Instale e inicie o [Ollama](https://ollama.com/) na máquina que executa o Django,
baixe um modelo DeepSeek compatível e confirme o nome com `ollama list`. Por
exemplo:

```bash
ollama pull deepseek-r1
```

O aplicativo usa `http://127.0.0.1:11434` e o modelo `deepseek-r1:latest` por padrão.
Se o nome do modelo for diferente, configure `OLLAMA_MODEL` no `.env`; também
é possível configurar `OLLAMA_BASE_URL` e `OLLAMA_TIMEOUT` (segundos). A
aplicação envia o texto extraído do currículo e da vaga somente para o endpoint
Ollama configurado (local por padrão); configure apenas uma instância confiável,
pois o texto enviado pode incluir dados pessoais. Para documentos
PDF, o arquivo precisa conter texto selecionável; PDFs digitalizados com
imagens não são processados. Os arquivos aceitos têm limite de 5 MB.
O resultado pode levar vários minutos; mantenha a página aberta. A resposta é
recebida em fluxo, e `OLLAMA_TIMEOUT` limita o tempo de espera por dados ou
conexão, não a duração total da geração. Se o limite for atingido antes de
começar a gerar, aumente `OLLAMA_TIMEOUT` no `.env` e reinicie o servidor.

### Lembretes periódicos e Telegram

O comando abaixo agenda e processa lembretes das contas ativas:

```bash
python manage.py enviar_lembretes
```

O primeiro lembrete de cada conta é previsto para 48 horas após a primeira
execução do comando ou a configuração do Telegram, o que ocorrer primeiro.
As próximas notificações são criadas pelo menos 48 horas após a anterior.
Se o comando ficar parado, o lembrete será criado na próxima execução, sem
recriar os períodos perdidos. A notificação na aplicação independe do Telegram.

Para executar automaticamente em Linux, configure o cron do usuário que executa
o projeto. Por exemplo, com `crontab -e`, adicione a linha abaixo, substituindo
o caminho pelo diretório absoluto do projeto:

```cron
0 * * * * cd "/caminho/para/gestor-de-vagas" && "/caminho/para/gestor-de-vagas/venv/bin/python" manage.py enviar_lembretes >> "/caminho/para/gestor-de-vagas/lembretes-cron.log" 2>&1
```

O cron verifica os lembretes a cada hora; o servidor e o cron precisam estar
em execução. Verifique o arquivo de log para identificar falhas.

Para receber também no Telegram:

1. Crie um bot com o [BotFather](https://t.me/BotFather) e configure
   `TELEGRAM_BOT_TOKEN` no `.env` do servidor. Nunca compartilhe ou versione
   esse token. Reinicie a aplicação após alterar a configuração.
2. Inicie o processo contínuo do bot em um terminal separado ou configure-o
   como serviço do servidor:

   ```bash
   python manage.py iniciar_bot_telegram
   ```

3. Abra uma conversa privada com o bot e envie `/start`. O bot responderá com
   o ID do seu chat. Em **Configurações > Telegram**, informe esse ID e salve.
   Cada chat pode estar associado a apenas uma conta.
4. Envie `/notificacoes` ao bot para consultar até as dez notificações não
   lidas mais recentes. Elas permanecem não lidas na aplicação. Para
   interromper o acesso e os lembretes no Telegram, apague o ID e salve.

O processo precisa permanecer ativo para responder aos comandos e é separado
do cron que envia lembretes. Ele usa `getUpdates`: remova qualquer webhook do
bot e não execute outro consumidor de atualizações com o mesmo token. Pedidos
com falha de envio são tentados novamente; uma interrupção após o Telegram
aceitar a resposta, mas antes da confirmação no banco, pode causar repetição.

O Telegram exige que cada usuário inicie a conversa com o bot. Envio recusado,
token inválido ou falha de conexão são registrados no log e deixam o lembrete
pendente para a próxima execução; corrigir ou remover o ID cancela os envios
pendentes para o endereço anterior. Em caso de interrupção após o Telegram
aceitar uma mensagem e antes da confirmação no banco, uma tentativa posterior
pode enviar a mensagem novamente.

## Testes

Com o ambiente virtual ativado e o banco configurado, execute:

```bash
python manage.py test
```

## Estrutura do projeto

- `app/`: configuração principal e rotas do Django.
- `empresa/`: empresas, vagas e candidaturas.
- `usuario/`: conta, perfil profissional e configurações.
- `templates/` e `static/`: páginas e arquivos estáticos da interface.

## Licença

Distribuído sob a [licença MIT](LICENSE).
