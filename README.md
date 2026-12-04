# Gestor de Vagas

O Gestor de Vagas, também chamado de VagaFlow na interface, é uma aplicação web
para organizar oportunidades de emprego e acompanhar candidaturas em um só lugar.
Ela permite registrar empresas e vagas encontradas durante a busca e acompanhar
o andamento de cada candidatura.

## Funcionalidades

- Cadastro de empresas e cadastro, edição e consulta de detalhes de vagas.
- Busca por cargo ou empresa e filtros por modelo de trabalho e tipo de emprego.
- Salvamento de vagas para acesso rápido no menu **Vagas salvas**.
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

As vagas exibidas em **Explorar vagas** são as cadastradas na própria conta;
não há integração com plataformas externas de vagas. As candidaturas também são
registros manuais: a aplicação não envia candidaturas ou dados às empresas.
Cada usuário pode registrar uma candidatura por vaga.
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
