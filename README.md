# Conferência Tributária NF-e

Aplicação web local para conferência tributária entre o XML oficial de uma NF-e e arquivos CSV/TXT exportados do ERP.

O projeto foi desenvolvido a partir de uma necessidade real do setor de CPD de uma rede de supermercados. Na rotina de entrada de notas fiscais no ERP Logus Retail, produtos já cadastrados podem estar vinculados a tabelas tributárias antigas ou incompatíveis. O ERP indica a existência de erro, mas muitas vezes não deixa claro qual produto está causando a divergência, exigindo conferência manual item por item.

A proposta da aplicação é reduzir esse trabalho manual, localizar rapidamente divergências tributárias e sugerir a tabela tributária mais compatível com o perfil fiscal do item.

## Principais recursos

- Upload de XML oficial da NF-e.
- Upload de CSV/TXT exportado do ERP.
- Cadastro interno da tabela tributária, sem necessidade de importar em toda conferência.
- Histórico de conferências realizadas.
- Identificação do funcionário responsável pela análise.
- Motor fiscal baseado em CST/CSOSN.
- Detecção de divergências em ICMS, CST, redução, ST, MVA e FCP.
- Sugestão de tabela tributária compatível.
- Interface web local, moderna e objetiva.
- Execução em rede local do escritório.

## O que o sistema não compara

Os campos abaixo são usados somente como apoio para localizar o item correspondente, não como divergência fiscal:

- Nome do produto.
- Descrição.
- Código interno.
- EAN.
- CFOP.
- Quantidade.
- Valor unitário.
- Valor total comercial.

## Tecnologias

- Python
- FastAPI
- SQLite
- Pandas
- HTML
- CSS
- JavaScript

## Estrutura do projeto

```text
conferencia-tributaria-nfe-v1-definitiva/
├── app/
│   ├── core.py
│   ├── db.py
│   ├── main.py
│   └── static/
│       ├── app.js
│       ├── index.html
│       └── styles.css
├── data/
│   ├── db/
│   ├── examples/
│   │   ├── erp_teste.csv
│   │   ├── nfe_teste.xml
│   │   └── tabela_tributaria_teste_logus.csv
│   ├── tables/
│   └── uploads/
├── docs/
├── run.py
├── requirements.txt
├── pyproject.toml
├── .gitignore
└── README.md
```

## Instalação

Recomendado: Python 3.12.

```bash
python -m venv venv
```

No Windows:

```bash
venv\Scripts\activate
```

No Linux/macOS:

```bash
source venv/bin/activate
```

Instale as dependências:

```bash
pip install -r requirements.txt
```

## Execução

```bash
python run.py
```

Acesse no navegador:

```text
http://127.0.0.1:8000
```

Para acesso por outros computadores da mesma rede, o terminal exibirá um endereço parecido com:

```text
http://192.168.0.10:8000
```

## Fluxo de uso

1. Cadastre uma vez a tabela tributária do ERP.
2. Informe o funcionário responsável.
3. Importe o XML oficial da NF-e.
4. Importe o CSV/TXT exportado do ERP.
5. Execute a conferência.
6. Analise os itens divergentes e a tabela sugerida.
7. Consulte conferências anteriores pelo histórico.

## Arquivos de exemplo

O diretório `data/examples` contém arquivos genéricos para teste:

- `nfe_teste.xml`
- `erp_teste.csv`
- `tabela_tributaria_teste_logus.csv`

Esses arquivos não representam uma nota real. Foram criados apenas para validar o funcionamento da aplicação.

## Aviso

Este sistema é uma ferramenta de apoio operacional. A validação fiscal final deve ser feita por profissional responsável, considerando as regras tributárias vigentes e as particularidades do ERP utilizado.

## Status

Versão 1 definitiva para uso interno e demonstração profissional.
