# Gestor de Vagas

Um sistema web desenvolvido para ajudar pessoas que estão procurando emprego a organizar e acompanhar suas candidaturas.

O projeto permite cadastrar vagas, empresas, etapas do processo seletivo, contatos e acompanhar o status de cada candidatura em um só lugar.

**Tecnologias:** Python, Django, PostgreSQL, HTML, CSS e JavaScript.

Após configurar o banco de dados, aplique as migrações com `python manage.py migrate`.
Na página inicial, use o ícone de marcador para salvar ou remover uma vaga; as
vagas salvas ficam disponíveis no menu **Vagas salvas**.
Em **Explorar vagas**, busque e filtre as vagas cadastradas na sua conta.
Nos detalhes de uma vaga ou em **Minhas candidaturas**, registre uma candidatura
já feita externamente. Acompanhe a lista e atualize o status e as notas. O
registro não envia dados à empresa.
Em **Configurações**, edite dados da conta, senha e tema. Em **Minha conta**,
edite o perfil profissional e adicione, edite ou remova habilidades, idiomas,
experiências e formações. Ao cadastrar uma habilidade, use as sugestões de
programação ou informe outro nome. Para idiomas, há sugestões de nomes e níveis
de fluência de iniciante a nativo.
