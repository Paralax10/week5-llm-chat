## Week 6 – Docker, SearXNG and Virtual Hosts

### Task A – Docker and SearXNG

SearXNG is running in a Docker container on a separate Pouta Linux server.

- **SearXNG:** http://195.148.20.243/salainenhakukone/
- **Docker container status (`docker ps`):** [Screenshot](Viikko6/docker-ps.png)
- **Docker resource usage (`docker stats`):** [Screenshot](Viikko6/docker-stats.png)

The SearXNG container is accessed through an Nginx reverse proxy.

### Task B – DNS, HTTPS and Virtual Hosts

Two virtual hosts are configured on the web server using separate document roots.

**Virtual host 1 – HTTP and HTTPS**
- HTTP: http://srv085.dyn.oulu.net
- HTTPS: https://srv085.dyn.oulu.net
- Document root: `/var/www/srv085`

**Virtual host 2 – HTTP**
- HTTP: http://fip-195-148-20-243.kaj.poutavm.fi
- Document root: `/var/www/fip`

Both virtual hosts serve different HTML content. The HTTPS virtual host uses the OAMK wildcard certificate for `*.dyn.oulu.net`.

# Week 5 – CI/CD and Self-Hosted LLM Chat

A Flask-based web chat application deployed to a CSC cPouta virtual
machine. The application uses a locally hosted language model through
Ollama and stores conversation history in MariaDB.

## Links

- **Chat:** http://195.148.20.243/viikko5/
- **Documentation:** http://195.148.20.243/viikko5/documentation
- **GitHub repository:** https://github.com/Paralax10/week5-llm-chat
- **GitHub Actions:** https://github.com/Paralax10/week5-llm-chat/actions

## Architecture

```text
Browser
   |
   v
Nginx (public HTTP, port 80)
   |
   | /viikko5/
   v
Gunicorn + Flask (127.0.0.1:5001)
   |
   +-------------------------+
   |                         |
   v                         v
Ollama                    MariaDB
127.0.0.1:11434           Local Unix socket
Local Qwen model          chatapp database
```

Nginx is the public entry point. The application and model servers
listen only on localhost. MariaDB is accessed through its local
Unix socket.

## Technology

- Python and Flask
- Gunicorn
- Nginx
- MariaDB and PyMySQL
- Ollama
- Qwen 3.5 0.8B
- pytest and Ruff
- GitHub Actions

## Project structure

```text
.
├── .github/
│   └── workflows/
│       └── ci-cd.yml
├── deploy/
│   └── deploy.sh
├── nginx/
│   └── viikko5.conf
├── systemd/
│   └── viikko5.service
├── static/
│   ├── app.js
│   └── style.css
├── templates/
│   ├── index.html
│   └── documentation.html
├── tests/
│   ├── conftest.py
│   └── test_app.py
├── app.py
├── config.py
├── requirements.txt
├── requirements-dev.txt
└── schema.sql
```

## Local development

Python 3.12 or newer is recommended.

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install development dependencies:

```bash
python -m pip install -r requirements-dev.txt
```

Run the linter and automated tests:

```bash
ruff check .
pytest -v
```

The automated tests use mocked database and Ollama connections.
They do not require a production MariaDB database or a running
language model.

## Database setup

The application uses a separate MariaDB database named `chatapp`.

Create the schema as a MariaDB administrator:

```bash
sudo mariadb < schema.sql
```

Create a dedicated database account and grant only the privileges
needed by the application:

```sql
CREATE USER 'chatapp'@'localhost'
IDENTIFIED BY 'REPLACE_WITH_A_STRONG_PASSWORD';

GRANT SELECT, INSERT ON chatapp.*
TO 'chatapp'@'localhost';

SHOW GRANTS FOR 'chatapp'@'localhost';
```

The application uses SELECT to retrieve history and INSERT to store
new user and assistant messages. Schema changes are performed
separately by an administrator.

## Ollama setup

Install Ollama on the server and download the selected model:

```bash
ollama pull qwen3.5:0.8b
ollama list
```

Ollama must listen only on localhost:

```text
127.0.0.1:11434
```

The application sends requests to the local Ollama API. The model
does not require an external model API or paid inference service.

## Production configuration

The application runs as the dedicated non-login Linux account
`chatapp`.

Production files and directories:

| Purpose | Location |
|---|---|
| Application | `/opt/chatapp/app` |
| Production virtual environment | `/opt/chatapp/venv` |
| Main environment file | `/etc/chatapp/chatapp.env` |
| Deployment commit SHA | `/etc/chatapp/deployment.env` |
| systemd unit | `/etc/systemd/system/viikko5.service` |
| Nginx snippet | `/etc/nginx/snippets/viikko5.conf` |

The main environment file must be created on the server and must
not be committed to Git. It contains the Flask secret key, MariaDB
password and application settings.

Example variable names (use real values only on the server):

```text
FLASK_SECRET_KEY=<server-generated-secret>
DB_UNIX_SOCKET=/run/mysqld/mysqld.sock
DB_NAME=chatapp
DB_USER=chatapp
DB_PASSWORD=<database-password>
OLLAMA_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3.5:0.8b
HISTORY_LIMIT=10
```

Protect the environment file:

```bash
sudo chown root:chatapp /etc/chatapp/chatapp.env
sudo chmod 640 /etc/chatapp/chatapp.env
```

The application directory and virtual-environment root use
mode `750`; application files use mode `640`. The service runs as `chatapp:chatapp`, not root.

## Nginx and systemd

The repository contains the Week 5 Nginx location configuration
in `nginx/viikko5.conf` and the systemd unit in
`systemd/viikko5.service`.

The existing Nginx server configuration includes:

```nginx
include snippets/viikko5.conf;
```

The Week 5 snippet proxies `/viikko5/` to
`http://127.0.0.1:5001/`.

The deployment script updates only the Week 5 Nginx snippet and
systemd unit. It does not replace the existing Nginx site
configuration or restart services belonging to earlier weeks.

## CI/CD pipeline

The workflow is located at:

```text
.github/workflows/ci-cd.yml
```

Every push and pull request runs the test job:

1. Check out the repository.
2. Install Python and development dependencies.
3. Run Ruff.
4. Run pytest.

The deployment job:

- Runs only for pushes to `main`.
- Depends on the test job succeeding (`needs: test`).
- Connects to the cPouta server using a dedicated SSH key.
- Copies the repository to a temporary server directory.
- Runs `deploy/deploy.sh` with the actual Git commit SHA.
- Installs dependencies and updates the application.
- Writes the deployed SHA to `/etc/chatapp/deployment.env`.
- Validates the Nginx configuration before reloading it.
- Restarts only `viikko5.service`.
- Checks `/viikko5/health` and verifies the returned commit SHA.

A failed test prevents the deployment job from running.

### GitHub Actions secrets

Configure these as repository Actions secrets:

| Secret | Purpose |
|---|---|
| `SERVER_HOST` | cPouta public floating IP |
| `SERVER_USER` | SSH deployment account |
| `DEPLOY_SSH_PRIVATE_KEY` | Dedicated deployment private key |
| `DEPLOY_KNOWN_HOSTS` | Verified server host key |

Do not commit private keys, passwords, environment files or other
credentials.

The deployment script requires the SSH deployment account to have
non-interactive sudo permission for the commands used by the script.

## Health endpoint

The health endpoint is available at:

```text
/viikko5/health
```

It returns the status and the actual Git commit SHA supplied by
the deployment process:

```json
{
  "status": "ok",
  "commit": "<deployed-git-commit-sha>"
}
```

The SHA is written to the server's deployment environment file
during deployment. It is not hardcoded in the application.

## Security and networking

- The application runs under the non-login `chatapp` account.
- MariaDB uses a dedicated `chatapp` database account.
- Environment files are protected with filesystem permissions.
- Ollama and Gunicorn listen on localhost only.
- Nginx is the public web entry point.
- SSH password authentication is disabled.
- SSH root login is disabled.
- GitHub Actions uses a separate deployment SSH key.

The cPouta security group permits SSH from changing GitHub-hosted
runner addresses. This uses a public source range for TCP port 22,
so SSH is reachable from the internet. Key-based authentication
and the SSH restrictions above are used to reduce exposure.

## Week 4 and database replication

The Week 5 chat database is stored on server A and is not configured
for replication to server B. Server B is a read-only replica in the
Week 4 setup and is therefore not suitable for storing new chat
messages.

## Testing and deployment evidence

The local automated suite currently contains six tests covering:

- Health endpoint and commit reporting.
- Homepage rendering.
- Documentation page rendering.
- Empty and invalid chat requests.
- A successful chat request using mocked MariaDB and Ollama services.

Server command outputs, deployment SHA checks, reboot verification,
and application/network checks are documented on the
[Week 5 documentation page](http://195.148.20.243/viikko5/documentation).


## Deployment history

### First successful deployment

- Commit: `522cc3d89e29037f146cb5838713798f8744ad1b`
- CI lint and test job: passed.
- Automatic deployment job: passed.
- Health endpoint: returned the exact deployed commit SHA.
- Week 2 application: remained accessible after deployment.

[View the first successful GitHub Actions run](https://github.com/Paralax10/week5-llm-chat/actions/runs/46304887034)

### Second successful deployment

- Commit: `f74c4d8`.
- CI test job: passed.
- Automatic deployment job: passed.
- Health endpoint: returned the deployed commit SHA.

[View the second successful GitHub Actions run](https://github.com/Paralax10/week5-llm-chat/actions/runs/46305504343).


### CI failure demonstration

- Commit: `a2cd0df`
- Ruff passed successfully.
- Pytest failed: `test_health_returns_commit` (1 failed, 5 passed).
- GitHub Actions validation failed.
- The dependent deployment job was skipped.
- Production remained on the previous successful version.
- The test assertion was restored and a passing recovery commit was deployed.

[View the failed GitHub Actions run](https://github.com/Paralax10/week5-llm-chat/actions/runs/46316838490)

## Reboot verification

The cPouta virtual machine was rebooted to verify automatic
service recovery and persistent application data.

After reconnecting to the VM:

- Nginx, MariaDB, Ollama and viikko5 were all active.
- MariaDB successfully executed `SELECT 1`.
- Ollama's API returned the installed model list.
- The Week 5 health endpoint returned HTTP 200.
- The Week 2 and Week 5 applications both returned HTTP 200.
- The previously stored conversation history was still available
  after reboot.

This verifies that the application starts automatically and that
conversation history persists across VM restarts.

The application and Ollama ports were also verified to listen only
on localhost. External connection attempts to ports 5001 and 11434
timed out, confirming that these services are not directly exposed
to the internet.
