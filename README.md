## Initial administrator

On first startup, the application creates `admin@tasktime.com` if the database has no `ADMIN` account. The password is read from the Git-ignored `secrets/bootstrap_admin_password.txt` file and only its hash is stored in the database.

## Run the application

You need Docker Desktop (or Docker Engine with the Compose plugin). Before starting the application, create a `secrets` directory in the project root and add these files:

- `secrets/app_db_password.txt` — a strong password for the PostgreSQL application user.
- `secrets/bootstrap_admin_password.txt` — the initial administrator's password (12–128 characters).
- `secrets/jwt_signing_key.txt` — a cryptographically random key of at least 32 bytes for signing JWTs.

Put only the secret value in each file. Do not commit these files or put secrets in the source code; the `secrets/` directory is excluded by `.gitignore`.

From the project root, start the services:

```sh
docker compose up --build -d
```

The Streamlit web interface is available at `http://localhost:8501`, the API is available at `http://localhost:8000`, and its interactive documentation is at `http://localhost:8000/docs`. Sign in with `admin@tasktime.com` and the password from `secrets/bootstrap_admin_password.txt` if the database did not already contain an administrator.

To check service status and view API logs:

```sh
docker compose ps
docker compose logs -f api
```

Stop the services with `docker compose down`. The PostgreSQL data volume is preserved.

## Run the SBD database environment (tasktime_sbd)

To start the SBD data service:
```sh
docker compose --profile sbd up -d db-sbd

docker compose --profile sbd start db-sbd

docker compose --profile sbd stop db-sbd
```
Connectting to DBeaver:

File -> New -> DBeaver Database Connection -> PostgreSQL and then connect to database using using the tasktime_sbd database settings on port 5434, user tasktime_app, and the password from secrets/app_db_password.txt

Right click on tasktime_sbd and click refresh then right click on tasktime_sbd -> SQL Editor -> New SQL script and paste there code from `schema.sql` and refresh.

Try tasktime -> Databases -> tasktime_sbd -> Schemas -> public -> Tables. You should see 10 newly created tables here.

Then in the VSC terminal type:
```
pip install faker numpy psycopg[binary]

python database/generating_data.py  
 ```

This script will create >19,000 new rows in the tasktime_sbd database. You will need to refresh the database again for them to load.