# LOCADORA SUPERA — V1.0

Sistema web de gestão de locação de motocicletas, desenvolvido em Python e Streamlit. Cobrança semanal, datas em DD/MM/AAAA, valores em reais, registros em caixa alta e banco de dados SQLite ou PostgreSQL.

## Módulos

- **Visão geral:** situação da frota, ocupação, locações ativas e, para administrador, recebimentos e vencimentos.
- **Frota:** placa única, marca/modelo, ano, cor, RENAVAM, chassi, KM, observações e inativação. O estado ALUGADA/EM MANUTENÇÃO/DISPONÍVEL é calculado automaticamente.
- **Locatários:** CPF/CNPJ único, telefone, e-mail, endereço, CNH, validade, observações. Pesquisa e edição.
- **Contratos:** retirada, número de contrato, moto, locatário, preço semanal, primeira data de vencimento, número de semanas, caução prevista, retorno e prorrogação. Geração de ficha operacional em PDF. Uma moto não pode ter duas locações ativas.
- **Financeiro:** parcelas semanais com filtro de vencidas, a vencer, pagas, parciais e canceladas; baixa integral/parcial, comprovante PDF, meios de pagamento e estorno controlado.
- **Manutenção:** abertura, prestador, serviço, quilometragem, orçamento/custo final, conclusão e bloqueio de disponibilidade.
- **Multas:** infração, vínculo opcional ao contrato responsável, protocolo, vencimento, total pago e total reembolsado.
- **Relatórios gerenciais:** PDF e CSV de frota, locatários, contratos, parcelas, recebimentos, manutenção, multas e resultado operacional.
- **Usuários:** administrador e operador, alteração de senha, inativação, histórico de alterações. Operador acessa frota, locatários e contratos; administrador também acessa os demais módulos e dados financeiros.

## Uso local (Windows)

1. Instale Python 3.11 ou 3.12, caso ainda não tenha instalado.
2. Extraia o ZIP. Abra a pasta `locadora_motos_V1` no computador.
3. No terminal aberto nessa pasta, instale as dependências:

```powershell
python -m pip install -r requirements.txt
```

4. Copie `.streamlit/secrets.example.toml` para `.streamlit/secrets.toml`. Edite a cópia: preencha `ADMIN_USER` e uma senha forte e exclusiva (`ADMIN_PASSWORD`, mínimo de 10 caracteres). Mantenha a base SQLite no teste local.
5. Inicie o sistema:

```powershell
python -m streamlit run app.py
```

6. O navegador abrirá o sistema. Entre com o usuário e a senha definidos por você. A conta inicial será criada uma única vez na base. Depois disso, o administrador altera as senhas no menu GESTÃO DE USUÁRIOS. Alterar `ADMIN_PASSWORD` nos segredos não redefine a senha de uma base que já possui usuários.

**Não existe login ou senha padrão nem acesso sem autenticação.** Após cinco tentativas incorretas da conta, o login fica temporariamente bloqueado por cinco minutos; um administrador pode redefinir a senha. A senha é armazenada como hash PBKDF2 com salt, nunca como texto puro.

## Publicação com banco online

O código está preparado para PostgreSQL compartilhado e para publicação em uma plataforma compatível com Streamlit.

1. Crie um repositório e envie o conteúdo da pasta (incluindo os três arquivos Python, `requirements.txt` e `.streamlit/config.toml`). Não envie banco local, senhas ou `.streamlit/secrets.toml`.
2. Crie um banco PostgreSQL privado com credenciais próprias. Use uma URI com TLS conforme orientação do provedor.
3. Na plataforma de hospedagem, configure o arquivo principal `app.py` e os segredos abaixo. Substitua os valores por dados reais; não coloque as senhas no código nem envie em conversas.

```toml
EMPRESA = "LOCADORA SUPERA"
ADMIN_USER = "SEU_USUARIO"
ADMIN_PASSWORD = "SUA_SENHA_FORTE_E_EXCLUSIVA"
DATABASE_URL = "postgresql://USUARIO:SENHA@HOST:PORTA/BANCO?sslmode=require"
```

4. Publique, acesse o endereço da hospedagem e teste com registros fictícios. O sistema exige autenticação própria.

A hospedagem e o banco não foram provisionados neste pacote. Para uso online permanente, não utilize SQLite em um disco temporário da hospedagem. Restringir acessos, manter TLS/HTTPS, fazer backup, aplicar atualizações de segurança e revisar as regras de proteção de dados pessoais são responsabilidades da instalação. Use um ambiente de testes antes de inserir dados reais de locatários.

## Fluxo sugerido

1. Cadastre a moto e o locatário.
2. Registre a retirada da moto em CONTRATOS DE LOCAÇÃO. Informe valor semanal, primeira data de vencimento e quantas semanas deseja gerar. O padrão inicial é quatro semanas; altere se necessário. A data da retirada deve ser hoje ou anterior.
3. O sistema gera as parcelas a cada sete dias. Use PRORROGAR LOCAÇÃO antes de terminar a sequência gerada. A prorrogação acrescenta novas parcelas, sem duplicar as anteriores.
4. Registre as baixas em FINANCEIRO. É possível receber em partes, respeitando o saldo. Estornos preservam o histórico.
5. Ao devolver a moto, informe data e KM; decida se deseja cancelar parcelas futuras que não receberam pagamentos. Os débitos vencidos continuam registrados.
6. Lance manutenções e multas; consulte os relatórios. A inativação preserva o histórico em vez de apagar contratos e pagamentos.

## Backup

Para SQLite, encerre o sistema e copie o arquivo `locadora.db` para um local protegido. Faça cópias periódicas. Para PostgreSQL, habilite cópias de segurança pelo provedor e verifique periodicamente a restauração em um ambiente de testes.

## Escopo da V1

A ficha de locação em PDF é um registro operacional, não um contrato jurídico firmado. Um modelo próprio da Locadora Supera poderá ser integrado posteriormente. A caução é registrada como valor previsto, sem movimentação de caixa própria nesta versão. As multas armazenam os totais acumulados e data informada, não lançamentos individuais. O relatório de resultado considera recebimentos de locação e reembolsos menos manutenção concluída e multas pagas; não é lucro contábil e não incorpora depreciação, impostos ou despesas avulsas. Não há emissão automática de boleto, Pix, WhatsApp ou assinatura eletrônica na V1.

## Testes

```powershell
python -m unittest -v test_sistema.py
python test_interface.py
```

Elaborado e validado com dados fictícios, SQLite, Python 3.12 e Streamlit 1.69. Inclui testes das regras de negócio e de navegação nos módulos e relatórios. PostgreSQL remoto e hospedagem devem ser testados com a configuração final.
