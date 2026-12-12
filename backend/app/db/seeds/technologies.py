from sqlalchemy.dialects.postgresql import insert

from app.db.database import AsyncSessionLocal
from app.models.employees import Technology


TECHNOLOGY_CATALOG = (
    ("Python", "BACKEND"),
    ("C", "BACKEND"),
    ("C++", "BACKEND"),
    ("Embedded C", "BACKEND"),
    ("Java", "BACKEND"),
    ("Java Spring Boot", "BACKEND"),
    ("C# .NET 8", "BACKEND"),
    ("Node.js", "BACKEND"),
    ("Go", "BACKEND"),
    ("Rust", "BACKEND"),
    ("FastAPI", "BACKEND"),
    ("React", "FRONTEND"),
    ("Angular", "FRONTEND"),
    ("Vue.js", "FRONTEND"),
    ("Streamlit", "FRONTEND"),
    ("JavaScript", "FRONTEND"),
    ("TypeScript", "FRONTEND"),
    ("HTML", "FRONTEND"),
    ("CSS", "FRONTEND"),
    ("SQL", "DATABASE"),
    ("Data Engineering", "DATABASE"),
    ("PostgreSQL", "DATABASE"),
    ("MySQL", "DATABASE"),
    ("Redis", "DATABASE"),
    ("MongoDB", "DATABASE"),
    ("Docker", "DEVOPS"),
    ("Kubernetes", "DEVOPS"),
    ("GitHub Actions", "DEVOPS"),
    ("Terraform", "DEVOPS"),
    ("Linux", "DEVOPS"),
    ("Git", "DEVOPS"),
    ("Pytest", "TESTING"),
    ("Unit Testing", "TESTING"),
    ("Integration Testing", "TESTING"),
    ("Playwright", "TESTING"),
    ("k6", "TESTING"),
    ("Slack", "COMMUNICATION"),
    ("Microsoft Teams", "COMMUNICATION"),
    ("Jira", "COMMUNICATION"),
)


async def ensure_technology_catalog() -> None:
    async with AsyncSessionLocal() as session:
        statement = insert(Technology).values(
            [
                {
                    "name": name,
                    "category": category,
                    "recommendation_guidelines": None,
                }
                for name, category in TECHNOLOGY_CATALOG
            ]
        )
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=[Technology.name],
                set_={
                    "category": statement.excluded.category,
                    "recommendation_guidelines": None,
                },
            )
        )
        await session.commit()
