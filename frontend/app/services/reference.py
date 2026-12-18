from services import api_client
from services.api_client import ApiError

def clients():
    return api_client.get_all("/clients")

def projects():
    return api_client.get_all("/projects")

def active_employees():
    """Aktywni pracownicy (ID, imię, nazwisko) – lista dostępna dla ADMIN i PM."""
    return api_client.get_all("/client-interactions/participants")

def technologies():
    """Katalog technologii; pusta lista, gdy rola nie ma do niego dostępu (403)."""
    try:
        return api_client.get("/technologies")
    except ApiError as error:
        if error.status_code == 403:
            return []
        raise

def project_members(project_id):
    return api_client.get(f"/projects/{project_id}/members")

def allocation_by_employee(project_list):
    totals = {}
    for project in project_list:
        if project["status"] == "COMPLETED":
            continue
        for member in project_members(project["project_id"]):
            employee_id = member["employee_id"]
            if employee_id not in totals:
                totals[employee_id] = 0
            totals[employee_id] = totals[employee_id] + member["allocation_percentage"]
    return totals

def person_name(person):
    return person["first_name"] + " " + person["last_name"]

def find_by_id(items, id_field, wanted_id):
    """Zwraca element listy, którego pole id_field ma wartość wanted_id."""
    for item in items:
        if item[id_field] == wanted_id:
            return item
    return None

def names_by_id(items, id_field, name_field):
    """Słownik {ID: nazwa}, np. {1: "Firma A"} – do list wyboru i tabel."""
    names = {}
    for item in items:
        names[item[id_field]] = item[name_field]
    return names

def employee_names(employees):
    """Słownik {ID pracownika: "Imię Nazwisko"}."""
    names = {}
    for employee in employees:
        names[employee["employee_id"]] = person_name(employee)
    return names