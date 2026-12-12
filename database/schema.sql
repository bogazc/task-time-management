CREATE TABLE employees (
    employee_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    first_name VARCHAR(50) NOT NULL,
    last_name VARCHAR(50) NOT NULL,
    email VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    system_role VARCHAR(30) NOT NULL,
    hourly_rate NUMERIC(10, 2) NOT NULL,
    is_active BOOLEAN NOT NULL,
    auth_version BIGINT NOT NULL,
    CONSTRAINT ck_employees_system_role CHECK (system_role IN ('ADMIN', 'PM', 'DEVELOPER', 'ANALYST', 'TESTER')),
    CONSTRAINT ck_employees_hourly_rate CHECK (hourly_rate >= 0)
);

CREATE TABLE technologies (
    technology_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    category VARCHAR(50) NOT NULL,
    recommendation_guidelines TEXT,
    CONSTRAINT ck_technologies_category CHECK (category IN ('BACKEND', 'FRONTEND', 'DATABASE', 'DEVOPS', 'TESTING', 'COMMUNICATION'))
);

CREATE TABLE employee_skills (
    employee_id INTEGER NOT NULL REFERENCES employees(employee_id) ON DELETE CASCADE,
    technology_id INTEGER NOT NULL REFERENCES technologies(technology_id) ON DELETE CASCADE,
    proficiency_level INTEGER NOT NULL,
    PRIMARY KEY (employee_id, technology_id),
    CONSTRAINT ck_employee_skills_proficiency_level CHECK (proficiency_level BETWEEN 1 AND 5)
);

CREATE TABLE clients (
    client_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_name VARCHAR(150) NOT NULL,
    contact_person VARCHAR(100) NOT NULL,
    contact_email VARCHAR(100) NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'LEAD',
    CONSTRAINT ck_clients_status CHECK (status IN ('LEAD', 'ACTIVE', 'INACTIVE'))
);

CREATE TABLE client_interactions (
    interaction_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_by_employee_id INTEGER NOT NULL REFERENCES employees(employee_id),
    interaction_type VARCHAR(30) NOT NULL,
    notes TEXT NOT NULL,
    interaction_date TIMESTAMP NOT NULL DEFAULT now(),
    CONSTRAINT ck_client_interactions_type CHECK (interaction_type IN ('MEETING', 'EMAIL', 'PHONE', 'CHANGE_REQUEST'))
);

CREATE TABLE client_interaction_clients (
    interaction_id INTEGER NOT NULL REFERENCES client_interactions(interaction_id) ON DELETE CASCADE,
    client_id INTEGER NOT NULL REFERENCES clients(client_id) ON DELETE CASCADE,
    PRIMARY KEY (interaction_id, client_id)
);

CREATE TABLE client_interaction_participants (
    interaction_id INTEGER NOT NULL REFERENCES client_interactions(interaction_id) ON DELETE CASCADE,
    employee_id INTEGER NOT NULL REFERENCES employees(employee_id),
    PRIMARY KEY (interaction_id, employee_id)
);

CREATE TABLE projects (
    project_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(client_id),
    manager_id INTEGER NOT NULL REFERENCES employees(employee_id),
    name VARCHAR(150) NOT NULL,
    description TEXT,
    complexity_level VARCHAR(20) NOT NULL,
    estimated_hours NUMERIC(8, 2),
    deadline DATE NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'PLANNING',
    CONSTRAINT ck_projects_complexity_level CHECK (complexity_level IN ('LOW', 'MEDIUM', 'HIGH', 'ENTERPRISE')),
    CONSTRAINT ck_projects_estimated_hours CHECK (estimated_hours >= 0),
    CONSTRAINT ck_projects_status CHECK (status IN ('PLANNING', 'IN_PROGRESS', 'ON_HOLD', 'COMPLETED'))
);

CREATE TABLE project_members (
    project_id INTEGER NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    employee_id INTEGER NOT NULL REFERENCES employees(employee_id) ON DELETE CASCADE,
    project_role VARCHAR(50) NOT NULL,
    allocation_percentage INTEGER NOT NULL,
    PRIMARY KEY (project_id, employee_id),
    CONSTRAINT ck_project_members_role CHECK (project_role IN ('TECH_LEAD', 'BACKEND_DEV', 'FRONTEND_DEV', 'QA_TESTER', 'ANALYST')),
    CONSTRAINT ck_project_members_allocation_percentage CHECK (allocation_percentage BETWEEN 1 AND 100)
);

CREATE TABLE project_tech_recommendations (
    project_id INTEGER NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    technology_id INTEGER NOT NULL REFERENCES technologies(technology_id) ON DELETE CASCADE,
    architect_notes TEXT,
    PRIMARY KEY (project_id, technology_id)
);

CREATE TABLE tasks (
    task_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    parent_task_id INTEGER REFERENCES tasks(task_id) ON DELETE CASCADE,
    assignee_id INTEGER REFERENCES employees(employee_id),
    required_technology_id INTEGER REFERENCES technologies(technology_id),
    title VARCHAR(200) NOT NULL,
    description TEXT,
    status VARCHAR(30) NOT NULL DEFAULT 'BACKLOG',
    estimated_hours NUMERIC(6, 2) NOT NULL,
    CONSTRAINT ck_tasks_status CHECK (status IN ('BACKLOG', 'TODO', 'IN_PROGRESS', 'REVIEW', 'DONE')),
    CONSTRAINT ck_tasks_estimated_hours CHECK (estimated_hours >= 0),
    CONSTRAINT ck_tasks_parent_not_self CHECK (parent_task_id IS NULL OR parent_task_id <> task_id)
);

CREATE TABLE time_logs (
    time_log_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    task_id INTEGER NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
    employee_id INTEGER NOT NULL REFERENCES employees(employee_id),
    work_date DATE NOT NULL,
    hours_spent NUMERIC(5, 2) NOT NULL,
    work_description TEXT NOT NULL,
    CONSTRAINT ck_time_logs_hours_spent CHECK (hours_spent > 0 AND hours_spent <= 24)
);