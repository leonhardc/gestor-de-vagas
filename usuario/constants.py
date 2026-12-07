estado_civil_choices = [
    ('solteiro', 'Solteiro'),
    ('casado', 'Casado'),
    ('divorciado', 'Divorciado'),
    ('viuvo', 'Viúvo'),
]

escolaridade_choices = [
    ('fundamental', 'Fundamental'),
    ('medio', 'Médio'),
    ('superior', 'Superior'),
    ('pos_graduacao', 'Pós-Graduação'),
]

nacionalidade_choices = [
    ('brasileiro', 'Brasileiro'),
    ('estrangeiro', 'Estrangeiro'),
]

nivel_choices = [
    ('iniciante', 'Iniciante'),
    ('intermediario', 'Intermediário'),
    ('avancado', 'Avançado'),
]

nivel_idioma_choices = [
    ('iniciante', 'Iniciante'),
    ('intermediario', 'Intermediário'),
    ('avancado', 'Avançado'),
    ('fluente', 'Fluente'),
    ('nativo', 'Nativo'),
]

sexo_choices = [
    ('masculino', 'Masculino'),
    ('feminino', 'Feminino'),
    ('outro', 'Outro'),
]

telefone_tipo_choices = [
    ('celular', 'Celular'),
    ('residencial', 'Residencial'),
    ('comercial', 'Comercial'),
]

CURRICULO_MAX_BYTES = 5 * 1024 * 1024
