-- 6.6
-- 6.6.1 Q1
SELECT t.task_id, t.title, t.status, p.name AS projekt, c.company_name AS klient
FROM tasks t
JOIN projects p ON p.project_id = t.project_id
JOIN clients c ON c.client_id = p.client_id
WHERE t.assignee_id = 10 AND t.status != 'DONE'
ORDER BY t.task_id;
-- 6.6.2 Q2 
SELECT e.first_name, e.last_name, SUM(tl.hours_spent) AS godziny
FROM time_logs tl
JOIN employees e ON e.employee_id = tl.employee_id
GROUP BY e.employee_id, e.first_name, e.last_name
HAVING SUM(tl.hours_spent) > 1500
ORDER BY godziny DESC;
-- 6.6.3 Q3
SELECT first_name, last_name, system_role, hourly_rate
FROM employees
WHERE hourly_rate > (SELECT AVG(hourly_rate) FROM employees)
ORDER BY hourly_rate DESC;
-- 6.6.4 Q4
SELECT t.task_id, t.title, p.name AS projekt, tech.name AS technologia
FROM tasks t
JOIN projects p ON p.project_id = t.project_id
JOIN technologies tech ON tech.technology_id = t.required_technology_id
WHERE t.assignee_id IS NULL
ORDER BY t.task_id;
-- 6.6.5 Q5
SELECT e.first_name, e.last_name, e.system_role, es.proficiency_level
FROM employees e
JOIN employee_skills es ON es.employee_id = e.employee_id
JOIN technologies t ON t.technology_id = es.technology_id
WHERE t.name = 'Python' AND es.proficiency_level >= 4
ORDER BY es.proficiency_level DESC, e.last_name;
-- 6.7
-- WIDOK
CREATE VIEW v_project_budget AS
SELECT p.project_id, p.name, p.estimated_hours,
       SUM(tl.hours_spent) AS actual_hours,
       ROUND(SUM(tl.hours_spent * e.hourly_rate), 2) AS actual_cost
FROM projects p
JOIN tasks t ON t.project_id = p.project_id
JOIN time_logs tl ON tl.task_id = t.task_id
JOIN employees e ON e.employee_id = tl.employee_id
GROUP BY p.project_id, p.name, p.estimated_hours;

SELECT * FROM v_project_budget ORDER BY actual_cost DESC;


-- FUNKCJA
CREATE FUNCTION claim_task(p_task_id INTEGER, p_employee_id INTEGER)
RETURNS BOOLEAN AS $$
BEGIN
    UPDATE tasks
    SET assignee_id = p_employee_id
    WHERE task_id = p_task_id AND assignee_id IS NULL;

    RETURN FOUND;
END;
$$ LANGUAGE plpgsql;

-- Szukanie zadania bez przypisanego pracownika
SELECT task_id FROM tasks WHERE assignee_id IS NULL ORDER BY 1 LIMIT 1;

-- Testowanie funkcji claim_task
SELECT claim_task(6, 10);   -- true
SELECT claim_task(6, 11);   -- false


-- WYZWALACZ
CREATE FUNCTION check_allocation()
RETURNS TRIGGER AS $$
DECLARE
    suma INTEGER;
BEGIN
    SELECT COALESCE(SUM(pm.allocation_percentage), 0) INTO suma
    FROM project_members pm
    JOIN projects p ON p.project_id = pm.project_id
    WHERE pm.employee_id = NEW.employee_id
      AND pm.project_id != NEW.project_id
      AND p.status IN ('PLANNING', 'IN_PROGRESS');

    IF suma + NEW.allocation_percentage > 100
       AND EXISTS (SELECT 1 FROM projects
                   WHERE project_id = NEW.project_id
                     AND status IN ('PLANNING', 'IN_PROGRESS')) THEN
        RAISE EXCEPTION 'Przekroczony limit alokacji 100 procent';
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_check_allocation
BEFORE INSERT OR UPDATE ON project_members
FOR EACH ROW EXECUTE FUNCTION check_allocation();

-- Szukanie pracownika z alokacją 100% w projektach w statusie PLANNING lub IN_PROGRESS
SELECT pm.employee_id, SUM(pm.allocation_percentage) AS suma
FROM project_members pm
JOIN projects p ON p.project_id = pm.project_id
WHERE p.status IN ('PLANNING', 'IN_PROGRESS')
GROUP BY pm.employee_id
HAVING SUM(pm.allocation_percentage) = 100
ORDER BY pm.employee_id;
-- Z listy pracowników wybieramy jednego tutaj 74 i szukamy projektu w którym nie pracuje
SELECT project_id FROM projects p
WHERE status = 'IN_PROGRESS'
  AND NOT EXISTS (SELECT 1 FROM project_members m
                  WHERE m.project_id = p.project_id AND m.employee_id = 74)
LIMIT 1;
-- Test na projekcie 1, który jest w statusie IN_PROGRESS i nie ma przypisanego pracownika 74
INSERT INTO project_members (project_id, employee_id, project_role, allocation_percentage)
VALUES (1, 74, 'ANALYST', 20);
-- 6.8
-- 6.8.1
SELECT tablename, indexname
FROM pg_indexes
WHERE schemaname = 'public'
ORDER BY tablename, indexname;
-- 6.8.3
-- Z1: wpisy pracownika od poczatku pazdziernika 2026
EXPLAIN ANALYZE
SELECT * FROM time_logs
WHERE employee_id = 48 AND work_date >= '2026-10-01';

-- Z2: wpisy do jednego zadania
EXPLAIN ANALYZE
SELECT tl.work_date, tl.hours_spent, e.last_name
FROM time_logs tl
JOIN employees e ON e.employee_id = tl.employee_id
WHERE tl.task_id = 100;

-- Z3: wpisy z jednego dnia
EXPLAIN ANALYZE
SELECT * FROM time_logs
WHERE work_date = '2026-11-20';

-- Z4: 20 najnowszych wpisow
EXPLAIN ANALYZE
SELECT * FROM time_logs
ORDER BY work_date DESC
LIMIT 20;

-- Z5: suma godzin kazdego pracownika od poczatku 2026 roku
EXPLAIN ANALYZE
SELECT employee_id, SUM(hours_spent)
FROM time_logs
WHERE work_date >= '2026-01-01'
GROUP BY employee_id;
-- 6.8.5
-- Selektywność
SELECT COUNT(DISTINCT employee_id) AS pracownicy,
       COUNT(DISTINCT task_id) AS zadania,
       COUNT(DISTINCT work_date) AS daty
FROM time_logs;
-- Tworzenie indeksów
CREATE INDEX idx_time_logs_employee_date ON time_logs (employee_id, work_date);
CREATE INDEX idx_time_logs_task ON time_logs (task_id);
CREATE INDEX idx_time_logs_date ON time_logs (work_date);
ANALYZE time_logs;
-- 6.9
-- 6.9.2
-- 6.9.3
-- 6.9.4
-- 6.9.5