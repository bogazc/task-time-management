import os
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
from faker import Faker

try:
    import psycopg
    DRIVER = "psycopg3"
except ImportError:
    try:
        import psycopg2
        from psycopg2.extras import execute_values
        DRIVER = "psycopg2"
    except ImportError as exc:
        raise SystemExit(
            "Brak sterownika PostgreSQL. Zainstaluj zaleznosci poleceniem:\n"
            "pip install faker numpy psycopg[binary]"
        ) from exc


SEED = 42
NUM_EMPLOYEES = 80
NUM_CLIENTS = 60
NUM_INTERACTIONS = 600
NUM_PROJECTS = 50
NUM_TASKS = 3_000
NUM_TIME_LOGS = 15_000

DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "5434"))
DB_NAME = os.getenv("DB_NAME", "tasktime_sbd")
DB_USER = os.getenv("DB_USER", "tasktime_app")


def load_db_password() -> str:
    if os.getenv("DB_PASSWORD"):
        return os.environ["DB_PASSWORD"].strip()

    script_dir = Path(__file__).resolve().parent
    candidate_paths = [
        script_dir.parent / "secrets" / "app_db_password.txt",
        Path("secrets/app_db_password.txt"),
    ]
    for path in candidate_paths:
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()

    raise FileNotFoundError(
        "Nie znaleziono pliku secrets/app_db_password.txt ani zmiennej DB_PASSWORD."
    )


def get_connection():
    if DB_NAME != "tasktime_sbd":
        raise RuntimeError(
            f"Zabezpieczenie: skrypt mozna uruchomic tylko na bazie 'tasktime_sbd' (wykryto: '{DB_NAME}')."
        )
    password = load_db_password()
    if DRIVER == "psycopg3":
        return psycopg.connect(
            host=DB_HOST,
            port=DB_PORT,
            dbname=DB_NAME,
            user=DB_USER,
            password=password,
        )
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=password,
    )


def bulk_insert(cur, table: str, columns: list[str], rows: list[tuple], page_size: int = 2000) -> None:
    if not rows:
        return
    cols_sql = ", ".join(columns)
    if DRIVER == "psycopg3":
        placeholders = ", ".join(["%s"] * len(columns))
        sql = f"INSERT INTO {table} ({cols_sql}) VALUES ({placeholders})"
        cur.executemany(sql, rows)
    else:
        sql = f"INSERT INTO {table} ({cols_sql}) VALUES %s"
        execute_values(cur, sql, rows, page_size=page_size)


TECHNOLOGIES_CATALOG = [
    ("Python", "BACKEND", "Preferowany jezyk API (FastAPI, Pydantic v2, SQLAlchemy 2.0)."),
    ("FastAPI", "BACKEND", "Asynchroniczne REST API ze schematami OpenAPI i JWT."),
    ("Node.js", "BACKEND", "Mikroserwisy czasu rzeczywistego i integracje webhook."),
    ("Java Spring Boot", "BACKEND", "Systemy klasy Enterprise z wysokim obciazeniem transakcyjnym."),
    ("Go", "BACKEND", "Uslugi niskopoziomowe i wysokowydajne przetwarzanie strumieni."),
    ("C# .NET 8", "BACKEND", "Aplikacje korporacyjne i integracje z ekosystemem Microsoft."),
    ("React", "FRONTEND", "Interfejsy SPA w TypeScript z zarzadzaniem stanem."),
    ("Angular", "FRONTEND", "Rozbudowane panele administracyjne B2B."),
    ("Vue.js", "FRONTEND", "Lekkie aplikacje klienckie i dashboardy analityczne."),
    ("Streamlit", "FRONTEND", "Szybkie prototypowanie narzedzi wewnetrznych i raportow BI."),
    ("TypeScript", "FRONTEND", "Obowiazkowe statyczne typowanie we wszystkich projektach webowych."),
    ("PostgreSQL", "DATABASE", "Domyslna relacyjna baza danych (3NF, CTE, indeksy B-tree)."),
    ("Redis", "DATABASE", "Warstwa cache w pamieci RAM oraz kolejki zadan."),
    ("MongoDB", "DATABASE", "Przechowywanie dokumentow o zmiennym schemacie."),
    ("Docker", "DEVOPS", "Konteneryzacja uslug i izolacja sieciowa srodowisk."),
    ("Kubernetes", "DEVOPS", "Orkiestracja klastrow produkcyjnych i autoskalowanie."),
    ("GitHub Actions", "DEVOPS", "Potoki CI/CD: testy automatyczne, lintery i budowanie obrazow."),
    ("Terraform", "DEVOPS", "Infrastruktura jako kod (IaC) w chmurze AWS/GCP."),
    ("Pytest", "TESTING", "Testy jednostkowe i integracyjne backendu Python."),
    ("Playwright", "TESTING", "Automatyczne testy E2E interfejsow przegladarkowych."),
    ("k6", "TESTING", "Testy wydajnosciowe i obciazeniowe API REST."),
    ("Slack", "COMMUNICATION", "Biezaca komunikacja zespolu i alerty z potokow CI/CD."),
    ("Microsoft Teams", "COMMUNICATION", "Spotkania statusowe z klientem i dokumentacja ustalen."),
    ("Jira", "COMMUNICATION", "Sledzenie zgloszen bledow i tablic sprintow."),
]

TASK_VERBS = [
    "Implementacja", "Refaktoryzacja", "Optymalizacja", "Testy integracyjne",
    "Projekt schematu", "Konfiguracja", "Analiza wymagan", "Integracja API",
    "Weryfikacja bezpieczenstwa", "Dokumentacja techniczna"
]

TASK_OBJECTS = [
    "modulu autoryzacji JWT", "raportu rentownosci projektow", "puli zadan wolnych",
    "walidacji formularzy klienta", "indeksow bazodanowych", "eksportu danych do CSV",
    "powiadomien e-mail", "widoku dashboardu PM", "kolejki zadan w tle",
    "polityki uprawnien RBAC", "migracji schematu Alembic", "filtrowania backlogu"
]

WORK_DESCRIPTIONS = [
    "Implementacja logiki biznesowej oraz obslugi wyjatkow w warstwie serwisow.",
    "Przygotowanie zapytan SQL oraz weryfikacja planow wykonania EXPLAIN ANALYZE.",
    "Code review zgloszen zespolu oraz poprawki po uwagach z testow QA.",
    "Analiza wymagan funkcjonalnych i dekompozycja epika na podzadania.",
    "Napisanie testow jednostkowych i integracyjnych dla nowych endpointow.",
    "Konfiguracja srodowiska kontenerowego oraz optymalizacja czasu odpowiedzi.",
    "Konsultacje architektoniczne z Tech Leadem i aktualizacja dokumentacji.",
]


def main() -> None:
    random.seed(SEED)
    rng = np.random.default_rng(SEED)
    fake = Faker("pl_PL")
    fake.seed_instance(SEED)

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            print(f"[1/8] Czyszczenie tabel w bazie '{DB_NAME}'...")
            cur.execute(
                """
                TRUNCATE TABLE
                    time_logs,
                    tasks,
                    project_tech_recommendations,
                    project_members,
                    projects,
                    client_interaction_participants,
                    client_interaction_clients,
                    client_interactions,
                    clients,
                    employee_skills,
                    technologies,
                    employees
                RESTART IDENTITY CASCADE;
                """
            )

            print(f"[2/8] Generowanie {NUM_EMPLOYEES} pracownikow...")
            roles = ["DEVELOPER", "TESTER", "ANALYST", "PM", "ADMIN"]
            role_weights = [0.55, 0.18, 0.12, 0.10, 0.05]
            role_rate_params = {
                "TESTER": (85.0, 14.0),
                "ANALYST": (115.0, 18.0),
                "DEVELOPER": (145.0, 26.0),
                "PM": (165.0, 22.0),
                "ADMIN": (150.0, 20.0),
            }

            sampled_roles = rng.choice(roles, size=NUM_EMPLOYEES, p=role_weights)
            sampled_roles[0] = "ADMIN"
            sampled_roles[1] = "ADMIN"
            for idx in range(2, 8):
                sampled_roles[idx] = "PM"

            used_emails = set()
            employees_rows = []
            pm_ids = []
            executor_ids = []

            demo_bcrypt_hash = "$2b$12$KIX9v6mQ8n2L7pR4sT1uWeO8z5A3c7E9g1I3k5M7o9Q1s3U5w7Y9a"

            for idx, role in enumerate(sampled_roles, start=1):
                first_name = fake.first_name()
                last_name = fake.last_name()
                base_email = f"{first_name.lower()}.{last_name.lower()}"
                trans = str.maketrans("ąćęłńóśźż", "acelnoszz")
                base_email = base_email.translate(trans)
                email = f"{base_email}@tasktime.pl"
                suffix = 2
                while email in used_emails:
                    email = f"{base_email}{suffix}@tasktime.pl"
                    suffix += 1
                used_emails.add(email)

                mu, sigma = role_rate_params[role]
                rate = float(np.clip(rng.normal(mu, sigma), 45.0, 320.0))
                rate = round(rate, 2)

                employees_rows.append(
                    (
                        first_name,
                        last_name,
                        email,
                        demo_bcrypt_hash,
                        str(role),
                        rate,
                        True,
                        0,
                    )
                )
                if role in ("PM", "ADMIN"):
                    pm_ids.append(idx)
                if role in ("DEVELOPER", "ANALYST", "TESTER"):
                    executor_ids.append(idx)

            bulk_insert(
                cur,
                "employees",
                [
                    "first_name",
                    "last_name",
                    "email",
                    "password_hash",
                    "system_role",
                    "hourly_rate",
                    "is_active",
                    "auth_version",
                ],
                employees_rows,
            )

            print(f"[3/8] Generowanie {len(TECHNOLOGIES_CATALOG)} technologii oraz matrycy kompetencji...")
            bulk_insert(
                cur,
                "technologies",
                ["name", "category", "recommendation_guidelines"],
                TECHNOLOGIES_CATALOG,
            )

            num_tech = len(TECHNOLOGIES_CATALOG)
            skills_rows = []
            prof_levels = [1, 2, 3, 4, 5]
            prof_weights = [0.08, 0.17, 0.35, 0.28, 0.12]

            for emp_id in range(1, NUM_EMPLOYEES + 1):
                n_skills = int(rng.integers(2, 7))
                chosen_techs = rng.choice(range(1, num_tech + 1), size=n_skills, replace=False)
                for tech_id in chosen_techs:
                    lvl = int(rng.choice(prof_levels, p=prof_weights))
                    skills_rows.append((emp_id, int(tech_id), lvl))

            bulk_insert(
                cur,
                "employee_skills",
                ["employee_id", "technology_id", "proficiency_level"],
                skills_rows,
            )

            print(f"[4/8] Generowanie {NUM_CLIENTS} klientow i {NUM_INTERACTIONS} interakcji CRM...")
            client_statuses = rng.choice(
                ["ACTIVE", "LEAD", "INACTIVE"],
                size=NUM_CLIENTS,
                p=[0.60, 0.25, 0.15],
            )
            clients_rows = []
            active_client_ids = []

            for c_id, c_status in enumerate(client_statuses, start=1):
                clients_rows.append(
                    (
                        fake.company(),
                        fake.name(),
                        fake.company_email(),
                        str(c_status),
                    )
                )
                if c_status == "ACTIVE":
                    active_client_ids.append(c_id)

            bulk_insert(
                cur,
                "clients",
                ["company_name", "contact_person", "contact_email", "status"],
                clients_rows,
            )

            interaction_types = rng.choice(
                ["EMAIL", "MEETING", "PHONE", "CHANGE_REQUEST"],
                size=NUM_INTERACTIONS,
                p=[0.42, 0.28, 0.18, 0.12],
            )
            now_dt = datetime(2026, 12, 1, 14, 0, 0)
            interactions_rows = []
            interaction_client_rows = []
            interaction_participant_rows = []
            for interaction_id, itype in enumerate(interaction_types, start=1):
                client_count = int(rng.integers(1, 4))
                client_ids = rng.choice(
                    range(1, NUM_CLIENTS + 1),
                    size=client_count,
                    replace=False,
                )
                employee_id = int(rng.choice(pm_ids))
                participant_count = int(rng.integers(1, 5))
                participant_ids = set(
                    int(selected_id)
                    for selected_id in rng.choice(
                        range(1, NUM_EMPLOYEES + 1),
                        size=participant_count,
                        replace=False,
                    )
                )
                participant_ids.add(employee_id)
                days_back = int(rng.integers(1, 540))
                minutes_offset = int(rng.integers(0, 600))
                idate = now_dt - timedelta(days=days_back, minutes=minutes_offset)
                note = f"[{itype}] {fake.sentence(nb_words=12)}"
                interactions_rows.append((employee_id, str(itype), note, idate))
                interaction_client_rows.extend(
                    (interaction_id, int(client_id)) for client_id in client_ids
                )
                interaction_participant_rows.extend(
                    (interaction_id, participant_id)
                    for participant_id in sorted(participant_ids)
                )

            bulk_insert(
                cur,
                "client_interactions",
                [
                    "created_by_employee_id",
                    "interaction_type",
                    "notes",
                    "interaction_date",
                ],
                interactions_rows,
            )
            bulk_insert(
                cur,
                "client_interaction_clients",
                ["interaction_id", "client_id"],
                interaction_client_rows,
            )
            bulk_insert(
                cur,
                "client_interaction_participants",
                ["interaction_id", "employee_id"],
                interaction_participant_rows,
            )

            print(f"[5/8] Generowanie {NUM_PROJECTS} projektow i zespolow projektowych...")
            complexities = ["LOW", "MEDIUM", "HIGH", "ENTERPRISE"]
            comp_weights = [0.20, 0.42, 0.26, 0.12]
            comp_hours = {
                "LOW": (180.0, 40.0),
                "MEDIUM": (520.0, 110.0),
                "HIGH": (1250.0, 250.0),
                "ENTERPRISE": (2800.0, 500.0),
            }
            proj_statuses = ["IN_PROGRESS", "COMPLETED", "PLANNING", "ON_HOLD"]
            proj_status_weights = [0.46, 0.34, 0.12, 0.08]

            projects_rows = []
            project_statuses_list = []

            for p_id in range(1, NUM_PROJECTS + 1):
                c_id = int(rng.choice(active_client_ids))
                m_id = int(rng.choice(pm_ids))
                comp = str(rng.choice(complexities, p=comp_weights))
                p_status = str(rng.choice(proj_statuses, p=proj_status_weights))
                mu_h, sigma_h = comp_hours[comp]
                est_h = round(float(np.clip(rng.normal(mu_h, sigma_h), 60.0, 6000.0)), 2)

                if p_status == "COMPLETED":
                    deadline = date(2026, 12, 1) - timedelta(days=int(rng.integers(10, 320)))
                else:
                    deadline = date(2026, 12, 1) + timedelta(days=int(rng.integers(15, 240)))

                proj_name = f"Platforma {fake.word().capitalize()} {p_id:02d}"
                proj_desc = fake.paragraph(nb_sentences=2)
                projects_rows.append(
                    (c_id, m_id, proj_name, proj_desc, comp, est_h, deadline, p_status)
                )
                project_statuses_list.append(p_status)

            bulk_insert(
                cur,
                "projects",
                [
                    "client_id", "manager_id", "name", "description",
                    "complexity_level", "estimated_hours", "deadline", "status"
                ],
                projects_rows,
            )

            active_allocation = {emp_id: 0 for emp_id in range(1, NUM_EMPLOYEES + 1)}
            members_rows = []
            project_team_map: dict[int, list[int]] = {}
            proj_roles = ["BACKEND_DEV", "FRONTEND_DEV", "QA_TESTER", "ANALYST", "TECH_LEAD"]
            proj_role_weights = [0.40, 0.25, 0.15, 0.10, 0.10]

            for p_id in range(1, NUM_PROJECTS + 1):
                is_active_proj = project_statuses_list[p_id - 1] in ("PLANNING", "IN_PROGRESS")
                team_size = int(rng.integers(4, 9))
                candidates = list(executor_ids)
                random.shuffle(candidates)
                selected_team = []

                for emp_id in candidates:
                    if len(selected_team) >= team_size:
                        break
                    if is_active_proj:
                        free_cap = 100 - active_allocation[emp_id]
                        if free_cap < 20:
                            continue
                        alloc = int(min(free_cap, rng.choice([20, 25, 40, 50])))
                        active_allocation[emp_id] += alloc
                    else:
                        alloc = int(rng.choice([25, 50, 75, 100]))

                    prole = str(rng.choice(proj_roles, p=proj_role_weights))
                    members_rows.append((p_id, emp_id, prole, alloc))
                    selected_team.append(emp_id)

                if not selected_team:
                    fallback_emp = int(rng.choice(executor_ids))
                    members_rows.append((p_id, fallback_emp, "BACKEND_DEV", 10))
                    selected_team.append(fallback_emp)

                project_team_map[p_id] = selected_team

            bulk_insert(
                cur,
                "project_members",
                ["project_id", "employee_id", "project_role", "allocation_percentage"],
                members_rows,
            )

            tech_rec_rows = []
            for p_id in range(1, NUM_PROJECTS + 1):
                rec_techs = rng.choice(range(1, num_tech + 1), size=4, replace=False)
                for t_id in rec_techs:
                    tech_rec_rows.append(
                        (p_id, int(t_id), f"Standard architektoniczny projektu #{p_id}.")
                    )

            bulk_insert(
                cur,
                "project_tech_recommendations",
                ["project_id", "technology_id", "architect_notes"],
                tech_rec_rows,
            )

            print(f"[6/8] Generowanie {NUM_TASKS} zadan (rozklad log-normalny estymacji)...")
            raw_task_hours = rng.lognormal(mean=2.2, sigma=0.75, size=NUM_TASKS)
            task_hours = np.clip(np.round(raw_task_hours * 2) / 2, 1.0, 120.0)

            task_statuses = ["DONE", "IN_PROGRESS", "TODO", "BACKLOG", "REVIEW"]
            task_status_weights = [0.42, 0.24, 0.16, 0.11, 0.07]
            sampled_task_statuses = rng.choice(task_statuses, size=NUM_TASKS, p=task_status_weights)

            num_root_tasks = 600
            tasks_rows = []
            task_meta = []

            for idx in range(NUM_TASKS):
                if idx < num_root_tasks:
                    p_id = (idx % NUM_PROJECTS) + 1
                    parent_id = None
                else:
                    parent_id = int(rng.integers(1, num_root_tasks + 1))
                    p_id = task_meta[parent_id - 1][0]

                t_status = str(sampled_task_statuses[idx])
                team = project_team_map[p_id]

                if t_status in ("BACKLOG", "TODO") and rng.random() < 0.35:
                    assignee = None
                else:
                    assignee = int(rng.choice(team))

                req_tech = int(rng.integers(1, num_tech + 1))
                title = f"{random.choice(TASK_VERBS)} - {random.choice(TASK_OBJECTS)} (#{idx + 1})"
                desc = fake.sentence(nb_words=10)
                est_h = float(task_hours[idx])

                tasks_rows.append(
                    (p_id, parent_id, assignee, req_tech, title, desc, t_status, est_h)
                )
                task_meta.append((p_id, assignee, t_status))

            bulk_insert(
                cur,
                "tasks",
                [
                    "project_id", "parent_task_id", "assignee_id", "required_technology_id",
                    "title", "description", "status", "estimated_hours"
                ],
                tasks_rows,
            )

            print(f"[7/8] Generowanie {NUM_TIME_LOGS} wpisow w tabeli time_logs...")
            loggable_task_ids = [
                t_id for t_id, (_, _, st) in enumerate(task_meta, start=1)
                if st in ("DONE", "REVIEW", "IN_PROGRESS")
            ]

            n_long = int(NUM_TIME_LOGS * 0.75)
            n_short = NUM_TIME_LOGS - n_long
            hours_long = rng.normal(loc=6.5, scale=1.4, size=n_long)
            hours_short = rng.normal(loc=2.0, scale=0.65, size=n_short)
            combined_hours = np.concatenate([hours_long, hours_short])
            rng.shuffle(combined_hours)
            final_hours = np.clip(np.round(combined_hours * 4) / 4, 0.25, 12.0)

            end_date = date(2026, 12, 1)
            day_offsets = (rng.beta(2.2, 1.3, size=NUM_TIME_LOGS) * 450).astype(int)

            time_logs_rows = []
            for idx in range(NUM_TIME_LOGS):
                t_id = int(rng.choice(loggable_task_ids))
                p_id, assignee, _ = task_meta[t_id - 1]
                emp_id = assignee if assignee is not None else int(rng.choice(project_team_map[p_id]))

                w_date = end_date - timedelta(days=int(day_offsets[idx]))
                if w_date.weekday() >= 5 and rng.random() < 0.92:
                    w_date -= timedelta(days=(w_date.weekday() - 4))

                h_spent = float(final_hours[idx])
                w_desc = random.choice(WORK_DESCRIPTIONS)
                time_logs_rows.append((t_id, emp_id, w_date, h_spent, w_desc))

            bulk_insert(
                cur,
                "time_logs",
                ["task_id", "employee_id", "work_date", "hours_spent", "work_description"],
                time_logs_rows,
                page_size=3000,
            )

            conn.commit()

            print("[8/8] Odswiezanie statystyk tabel (ANALYZE)...")
            cur.execute("ANALYZE;")
            conn.commit()

            print("\n=== PODSUMOWANIE WYGENEROWANYCH DANYCH ===")
            tables = [
                "employees", "technologies", "employee_skills", "clients",
                "client_interactions", "client_interaction_clients",
                "client_interaction_participants", "projects", "project_members",
                "project_tech_recommendations", "tasks", "time_logs"
            ]
            total_rows = 0
            for tbl in tables:
                cur.execute(f"SELECT COUNT(*) FROM {tbl};")
                cnt = cur.fetchone()[0]
                total_rows += cnt
                print(f"  - {tbl:<30}: {cnt:>8} wierszy")
            print(f"  LACZNIE WE WSZYSTKICH TABELACH : {total_rows:>8} wierszy")

            print(
                f"\nStatystyki kontrolne tasks.estimated_hours (rozklad log-normalny): "
                f"srednia={np.mean(task_hours):.2f}h, mediana={np.median(task_hours):.2f}h, "
                f"odch.std={np.std(task_hours, ddof=1):.2f}h"
            )
            print(
                f"Statystyki kontrolne time_logs.hours_spent (mieszanka normalna): "
                f"srednia={np.mean(final_hours):.2f}h, mediana={np.median(final_hours):.2f}h, "
                f"odch.std={np.std(final_hours, ddof=1):.2f}h"
            )
    finally:
        conn.close()


if __name__ == "__main__":
    main()