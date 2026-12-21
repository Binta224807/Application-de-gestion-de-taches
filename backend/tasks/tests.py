from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Company, CompanyMember, Project, Task, UserProfile


class NovaTaskPersistenceTests(TestCase):

    def setUp(self):

        self.client = APIClient()
        self.user = User.objects.create_user(
            username="alice",
            password="password123",
        )
        UserProfile.objects.create(user=self.user)
        self.client.force_authenticate(self.user)

    def test_personal_project_and_task_survive_reload(self):

        project_response = self.client.post(
            "/api/projects/",
            {"name": "Projet Alpha"},
            format="json",
        )

        self.assertEqual(project_response.status_code, 201)
        project_id = project_response.data["id"]

        task_response = self.client.post(
            "/api/tasks/",
            {
                "title": "Préparer le rapport",
                "project_id": project_id,
            },
            format="json",
        )

        self.assertEqual(task_response.status_code, 201)
        task_id = task_response.data["id"]

        self.assertTrue(Project.objects.filter(id=project_id).exists())
        self.assertTrue(Task.objects.filter(id=task_id).exists())

        projects = self.client.get("/api/projects/?space=personal")
        tasks = self.client.get("/api/tasks/?space=personal")

        self.assertEqual(projects.status_code, 200)
        self.assertEqual(tasks.status_code, 200)
        self.assertEqual(len(projects.data), 1)
        self.assertEqual(len(tasks.data), 1)
        self.assertEqual(tasks.data[0]["title"], "Préparer le rapport")

    def test_me_returns_personal_and_company_spaces(self):

        company = Company.objects.create(
            name="Acme",
            owner=self.user,
        )
        CompanyMember.objects.create(
            company=company,
            user=self.user,
            is_admin=True,
            title="Administrateur",
        )
        profile = self.user.profile
        profile.company = company
        profile.is_admin = True
        profile.save()

        response = self.client.get("/api/me/")

        self.assertEqual(response.status_code, 200)
        space_ids = {space["id"] for space in response.data["spaces"]}
        self.assertIn("personal", space_ids)
        self.assertIn(company.id, space_ids)

    def test_company_task_is_isolated_from_personal_space(self):

        company = Company.objects.create(
            name="Acme",
            owner=self.user,
        )
        CompanyMember.objects.create(
            company=company,
            user=self.user,
            is_admin=True,
        )
        profile = self.user.profile
        profile.company = company
        profile.is_admin = True
        profile.save()

        personal_task = self.client.post(
            "/api/tasks/?space=personal",
            {"title": "Tâche personnelle"},
            format="json",
        )
        company_task = self.client.post(
            f"/api/tasks/?space={company.id}",
            {"title": "Tâche entreprise"},
            format="json",
        )

        self.assertEqual(personal_task.status_code, 201)
        self.assertEqual(company_task.status_code, 201)
        self.assertIsNone(Task.objects.get(id=personal_task.data["id"]).company)
        self.assertEqual(
            Task.objects.get(id=company_task.data["id"]).company_id,
            company.id,
        )

        personal_tasks = self.client.get("/api/tasks/?space=personal")
        company_tasks = self.client.get(f"/api/tasks/?space={company.id}")

        self.assertEqual(
            [task["title"] for task in personal_tasks.data],
            ["Tâche personnelle"],
        )
        self.assertEqual(
            [task["title"] for task in company_tasks.data],
            ["Tâche entreprise"],
        )
