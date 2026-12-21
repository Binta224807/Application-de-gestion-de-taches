from datetime import timedelta

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Avg, Count, Q
from django.utils import timezone

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import (
    AllowAny,
    IsAuthenticated
)
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    Project,
    ProjectDocument,
    ProjectComment,
    ProjectStatus,
    Category,
    Tag,
    Task,
    Goal,
    Notification,
    Comment,
    Company,
    CompanyMember,
    UserProfile,
    UserRole,
    TaskStatus,
    GoalStatus,
    Priority,
    NotificationType,
)

from .permissions import (
    is_ceo,
    is_org_admin,
    is_company_member,
    get_company_membership,
    resolve_space,
    get_user_company,
    IsCEOOrAdmin,
    HasCompanyAccess,
    IsCompanyMember,
    IsTaskAccessible,
    IsCEOOrTaskAssignee,
    IsCompanyOwner,
)

from .serializers import (
    ProjectSerializer,
    ProjectDocumentSerializer,
    ProjectCommentSerializer,
    CategorySerializer,
    TagSerializer,
    TaskSerializer,
    GoalSerializer,
    NotificationSerializer,
    CommentSerializer,
    CompanySerializer,
    UserProfileSerializer,
    UserSerializer,
)


# ============================================================
# UTILITAIRES
# ============================================================


def create_notification(
    title,
    message,
    recipient,
    notification_type=NotificationType.INFO,
    sender=None,
    task=None,
):

    notification = Notification.objects.create(
        title=title,
        message=message,
        user=recipient,
        sender=sender,
        task=task,
        notification_type=notification_type,
    )

    return notification


def notify_task_assigned(task, actor, recipients=None):

    if recipients is None:

        recipients = task.assigned_to.all()

    for recipient in recipients:

        if recipient == actor:

            continue

        create_notification(
            title="Nouvelle tâche assignée",
            message=(
                f"{actor.username} vous a assigné la tâche « {task.title} »."
            ),
            recipient=recipient,
            sender=actor,
            task=task,
            notification_type=NotificationType.INFO,
        )


def notify_task_unassigned(task, actor, recipients):

    for recipient in recipients:

        if recipient == actor:

            continue

        create_notification(
            title="Tâche retirée",
            message=(
                f"{actor.username} vous a retiré de la tâche « {task.title} »."
            ),
            recipient=recipient,
            sender=actor,
            task=task,
            notification_type=NotificationType.WARNING,
        )


_STATUS_NOTIF = {

    TaskStatus.IN_PROGRESS: (
        "Tâche commencée",
        "a commencé",
        NotificationType.INFO,
    ),

    TaskStatus.DONE: (
        "Tâche terminée",
        "a terminé",
        NotificationType.SUCCESS,
    ),

    TaskStatus.REVIEW: (
        "Tâche à vérifier",
        "a mis en vérification",
        NotificationType.INFO,
    ),

    TaskStatus.TODO: (
        "Tâche remise à faire",
        "a remis à faire",
        NotificationType.WARNING,
    ),

}


def _task_watchers(task, actor):

    # Personnes concernées par la tâche : créateur (assigneur)
    # + assignés, sauf l'auteur de l'action.

    watchers = {task.user, *task.assigned_to.all()}

    watchers.discard(actor)

    return watchers


def notify_status_change(task, previous_status, actor):

    if task.status == previous_status:

        return

    spec = _STATUS_NOTIF.get(task.status)

    if not spec:

        return

    title, verb, notif_type = spec

    for recipient in _task_watchers(task, actor):

        create_notification(
            title=title,
            message=(
                f"{actor.username} {verb} la tâche « {task.title} »."
            ),
            recipient=recipient,
            sender=actor,
            task=task,
            notification_type=notif_type,
        )


_TRACKED_FIELDS = {

    "title": "le titre",
    "description": "la description",
    "due_date": "l'échéance",
    "priority": "la priorité",

}


def notify_task_updated(task, actor, changed_fields):

    labels = [
        _TRACKED_FIELDS[f]
        for f in changed_fields
        if f in _TRACKED_FIELDS
    ]

    if not labels:

        return

    watchers = _task_watchers(task, actor)

    if not watchers:

        return

    for recipient in watchers:

        create_notification(
            title="Tâche modifiée",
            message=(
                f"{actor.username} a modifié "
                f"{', '.join(labels)} de la tâche « {task.title} »."
            ),
            recipient=recipient,
            sender=actor,
            task=task,
            notification_type=NotificationType.INFO,
        )




def _space_queryset(model, request, ordering="-created_at"):

    company, ok = resolve_space(request)

    if not ok:

        return model.objects.none()

    if company is None:

        return model.objects.filter(
            company__isnull=True,
            user=request.user
        ).order_by(ordering)

    return model.objects.filter(
        company=company
    ).order_by(ordering)



def _scoped_tasks(request, include_deleted=False):

    company, ok = resolve_space(request)

    if not ok:

        return Task.objects.none()

    qs = Task.objects.filter(
        is_deleted=include_deleted
    )

    if company is None:

        return qs.filter(
            company__isnull=True,
            user=request.user
        )

    qs = qs.filter(company=company)

    if is_org_admin(request.user, company):

        return qs

    return qs.filter(
        Q(assigned_to=request.user)
        | Q(user=request.user)
        | Q(project__lead=request.user)
        | Q(project__members=request.user)
    ).distinct()


def _get_accessible_task(request, pk, deleted=False):

    from .permissions import task_is_accessible

    try:

        task = Task.objects.get(
            id=pk,
            is_deleted=deleted
        )

    except Task.DoesNotExist:

        return None

    if task_is_accessible(task, request.user):

        return task

    return None

# ============================================================
# ENTREPRISES
# ============================================================


class CompanyViewSet(viewsets.ModelViewSet):

    serializer_class = CompanySerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):

        user = self.request.user

        return Company.objects.filter(
            Q(owner=user)
            | Q(memberships__user=user)
            | Q(employees__user=user)
        ).distinct()

    @transaction.atomic
    def perform_create(self, serializer):

        company = serializer.save(
            owner=self.request.user
        )

        CompanyMember.objects.create(
            company=company,
            user=self.request.user,
            is_admin=True,
            title=self.request.data.get("title") or "Administrateur",
        )

        profile, _ = UserProfile.objects.get_or_create(
            user=self.request.user
        )

        profile.company = company
        profile.is_admin = True
        profile.title = self.request.data.get("title") or "Administrateur"
        profile.save(
            update_fields=[
                "company",
                "is_admin",
                "title",
            ]
        )

    def get_object(self):

        obj = super().get_object()

        if not is_company_member(
            self.request.user, obj
        ):

            from django.http import Http404

            raise Http404(
                "Organisation introuvable."
            )

        return obj

    def update(self, request, *args, **kwargs):

        company = self.get_object()

        if not is_org_admin(
            request.user, company
        ):

            return Response(
                {"error": "Action réservée aux administrateurs."},
                status=status.HTTP_403_FORBIDDEN
            )

        return super().update(
            request, *args, **kwargs
        )

    def destroy(self, request, *args, **kwargs):

        company = self.get_object()

        if company.owner != request.user:

            return Response(
                {"error": "Seul le propriétaire peut supprimer l'organisation."},
                status=status.HTTP_403_FORBIDDEN
            )

        return super().destroy(
            request, *args, **kwargs
        )

    @action(detail=False, methods=["post"])
    def join(self, request):

        code = request.data.get("invite_code", "").strip()

        if not code:

            return Response(
                {"error": "Code d'invitation requis."},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:

            company = Company.objects.get(
                invite_code=code.strip().upper()
            )

        except Company.DoesNotExist:

            return Response(
                {"error": "Code d'invitation invalide."},
                status=status.HTTP_404_NOT_FOUND
            )

        CompanyMember.objects.update_or_create(
            company=company,
            user=request.user,
            defaults={
                "is_admin": False,
                "title": request.data.get("title") or "Membre",
            },
        )

        profile, _ = UserProfile.objects.get_or_create(
            user=request.user
        )

        profile.company = company
        profile.is_admin = False
        profile.title = request.data.get("title") or "Membre"
        profile.save(
            update_fields=[
                "company",
                "is_admin",
                "title",
            ]
        )

        return Response({
            "message": f"Bienvenue dans {company.name} !",
            "company": CompanySerializer(company).data,
        })

    @action(detail=False, methods=["post"])
    def leave(self, request):

        profile = getattr(request.user, "profile", None)

        target_id = request.data.get("company_id")

        if target_id:

            company = Company.objects.filter(
                id=target_id
            ).first()

            if not company or not is_company_member(
                request.user, company
            ):

                return Response(
                    {"error": "Organisation introuvable."},
                    status=status.HTTP_404_NOT_FOUND
                )

        else:

            company = profile.company if profile else None

        if not company:

            return Response(
                {"error": "Aucune organisation."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if company.owner == request.user:

            return Response(
                {"error": "Le propriétaire ne peut pas quitter son organisation."},
                status=status.HTTP_400_BAD_REQUEST
            )

        membership = get_company_membership(request.user, company)

        if not membership:

            return Response(
                {"error": "Vous n'êtes pas membre de cette organisation."},
                status=status.HTTP_400_BAD_REQUEST
            )

        membership.delete()

        if profile.company_id == company.id:

            profile.company = None
            profile.is_admin = False
            profile.title = ""
            profile.save(
                update_fields=[
                    "company",
                    "is_admin",
                    "title",
                ]
            )

        return Response({
            "message": "Vous avez quitté l'organisation."
        })

    @action(
        detail=True,
        methods=["post"]
    )
    def regenerate_code(self, request, pk=None):

        company = self.get_object()

        if not is_org_admin(request.user, company):

            return Response(
                {"error": "Action réservée aux administrateurs."},
                status=status.HTTP_403_FORBIDDEN
            )

        company.regenerate_invite_code()

        return Response({
            "invite_code": company.invite_code
        })

    @action(
        detail=True,
        methods=["get", "patch", "post"]
    )
    def members(self, request, pk=None):

        company = self.get_object()

        if request.method == "GET":

            profiles = list(
                UserProfile.objects.filter(
                    Q(company=company) | Q(user__company_memberships__company=company)
                ).select_related("user").distinct()
            )
            memberships = {
                membership.user_id: membership
                for membership in CompanyMember.objects.filter(
                    company=company
                )
            }

            return Response([
                {
                    "id": profile.user.id,
                    "profile_id": profile.id,
                    "username": profile.user.username,
                    "email": profile.user.email,
                    "title": (
                        memberships.get(profile.user_id).title
                        if profile.user_id in memberships
                        else profile.title
                    ),
                    "is_admin": (
                        memberships[profile.user_id].is_admin
                        if profile.user_id in memberships
                        else profile.is_admin
                    ),
                    "role": profile.role,
                    "is_owner": company.owner_id == profile.user.id,
                }
                for profile in profiles
            ])

        if not is_org_admin(request.user, company):

            return Response(
                {"error": "Action réservée aux administrateurs."},
                status=status.HTTP_403_FORBIDDEN
            )

        # POST : le responsable crée un compte employé

        if request.method == "POST":

            username = request.data.get("username", "").strip()
            password = request.data.get("password", "")

            if not username or not password:

                return Response(
                    {"error": "Identifiant et mot de passe requis."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if User.objects.filter(
                username=username
            ).exists():

                return Response(
                    {"error": "Cet identifiant existe déjà."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            member_user = User.objects.create_user(
                username=username,
                email=request.data.get("email", ""),
                password=password
            )

            membership = CompanyMember.objects.create(
                user=member_user,
                company=company,
                is_admin=bool(request.data.get("is_admin")),
                title=request.data.get("title") or "Membre",
            )

            profile = UserProfile.objects.create(
                user=member_user,
                company=company,
                role=UserRole.EMPLOYEE,
                is_admin=membership.is_admin,
                title=membership.title,
            )

            return Response({
                "message": f"Compte créé pour {username}.",
                "member": {
                    "id": member_user.id,
                    "profile_id": profile.id,
                    "username": member_user.username,
                    "title": profile.title,
                    "is_admin": profile.is_admin,
                    "is_owner": False,
                },
            }, status=status.HTTP_201_CREATED)

        # PATCH : modification titre / admin

        from django.shortcuts import get_object_or_404

        member = get_object_or_404(
            UserProfile,
            id=request.data.get("profile_id"),
            company=company
        )

        if member.user_id == company.owner_id:

            return Response(
                {"error": "Impossible de modifier le propriétaire."},
                status=status.HTTP_400_BAD_REQUEST
            )

        membership = CompanyMember.objects.filter(
            company=company,
            user=member.user,
        ).first()

        if membership:

            membership.title = request.data.get("title", membership.title)
            membership.is_admin = bool(request.data.get("is_admin", membership.is_admin))
            membership.save(update_fields=["title", "is_admin"])

        member.title = membership.title if membership else request.data.get("title", member.title)
        member.is_admin = membership.is_admin if membership else bool(request.data.get("is_admin", member.is_admin))
        member.save(update_fields=["title", "is_admin"])

        return Response({
            "message": "Membre mis à jour."
        })


# ============================================================
# EMPLOYES
# ============================================================


class EmployeeListAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        company, ok = resolve_space(request)

        if not ok or company is None:

            return Response(
                {"error": "Aucune organisation active."},
                status=status.HTTP_400_BAD_REQUEST
            )

        member_ids = set(
            CompanyMember.objects.filter(
                company=company
            ).values_list("user_id", flat=True)
        )
        member_ids.update(
            UserProfile.objects.filter(
                company=company
            ).values_list("user_id", flat=True)
        )

        employees = User.objects.filter(
            id__in=member_ids
        ).select_related("profile")

        serializer = UserSerializer(employees, many=True)

        return Response(serializer.data)


# ============================================================
# PROFILS
# ============================================================


class UserProfileViewSet(viewsets.ModelViewSet):

    serializer_class = UserProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):

        return UserProfile.objects.filter(
            user=self.request.user
        )


# ============================================================
# PROJETS
# ============================================================


class ProjectViewSet(viewsets.ModelViewSet):

    serializer_class = ProjectSerializer
    permission_classes = [IsAuthenticated, HasCompanyAccess]

    def get_queryset(self):

        qs = _space_queryset(
            Project,
            self.request,
            "-created_at"
        )

        company, _ = resolve_space(self.request)

        # En organisation, un non-admin ne voit que les
        # projets dont il est responsable, membre ou créateur

        if (
            company is not None
            and not is_org_admin(self.request.user, company)
        ):

            qs = qs.filter(
                Q(lead=self.request.user)
                | Q(members=self.request.user)
                | Q(user=self.request.user)
            ).distinct()

        p = self.request.query_params

        # Recherche rapide (nom, description, objectifs)

        search = p.get("search")

        if search:

            qs = qs.filter(
                Q(name__icontains=search)
                | Q(description__icontains=search)
                | Q(objectives__icontains=search)
            )

        # Filtres dynamiques de la bibliothèque

        if p.get("status"):

            qs = qs.filter(status=p["status"])

        if p.get("department"):

            qs = qs.filter(department=p["department"])

        if p.get("category"):

            qs = qs.filter(category=p["category"])

        if p.get("lead"):

            qs = qs.filter(lead_id=p["lead"])

        if p.get("member"):

            qs = qs.filter(members__id=p["member"])

        if p.get("year"):

            qs = qs.filter(created_at__year=p["year"])

        if p.get("mine") == "true":

            qs = qs.filter(
                Q(lead=self.request.user)
                | Q(members=self.request.user)
                | Q(user=self.request.user)
            ).distinct()

        if p.get("templates") == "true":

            qs = qs.filter(is_template=True)

        # Tri

        ordering = p.get("ordering")

        allowed = {
            "name": "name",
            "-name": "-name",
            "deadline": "deadline",
            "-deadline": "-deadline",
            "created": "created_at",
            "-created": "-created_at",
            "status": "status",
        }

        if ordering in allowed:

            qs = qs.order_by(allowed[ordering])

        return qs.distinct()

    def _check_manage(self, project):

        from .permissions import can_manage_project

        if not can_manage_project(self.request.user, project):

            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied(
                "Vous n'avez pas les droits sur ce projet."
            )

    def get_object(self):

        obj = super().get_object()

        if self.action in (
            "update",
            "partial_update",
            "destroy",
            "duplicate",
        ):

            self._check_manage(obj)

        # Upload / suppression de documents : gestionnaires

        if self.action == "documents" and (
            self.request.method != "GET"
        ):

            self._check_manage(obj)

        if self.action == "document_detail" and (
            self.request.method == "DELETE"
        ):

            self._check_manage(obj)

        return obj

    @transaction.atomic
    def perform_create(self, serializer):

        from .permissions import can_create_project

        company, _ = resolve_space(self.request)

        if not can_create_project(
            self.request.user, company
        ):

            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied(
                "Seul un administrateur peut créer un projet."
            )

        serializer.save(
            user=self.request.user,
            company=company
        )

    # --------------------------------------------------
    # DUPLICATION
    # --------------------------------------------------

    @action(detail=True, methods=["post"])
    def duplicate(self, request, pk=None):

        source = self.get_object()

        data = request.data or {}

        copy = Project.objects.create(
            user=request.user,
            company=source.company,
            name=(
                data.get("name")
                or f"{source.name} (copie)"
            ),
            description=(
                source.description
                if data.get("include_info", True)
                else ""
            ),
            objectives=(
                source.objectives
                if data.get("include_info", True)
                else ""
            ),
            notes=(
                source.notes
                if data.get("include_info", True)
                else ""
            ),
            decisions=(
                source.decisions
                if data.get("include_info", True)
                else ""
            ),
            color=source.color,
            icon=source.icon,
            category=source.category,
            department=source.department,
            priority=source.priority,
            is_template=False,
            status=ProjectStatus.DRAFT,
        )

        if data.get("include_members", True):

            copy.members.set(source.members.all())

            copy.lead = source.lead

            copy.save()

        if data.get("include_tasks", False):

            for task in source.tasks.all():

                new_task = Task.objects.create(
                    user=request.user,
                    company=task.company,
                    title=task.title,
                    description=task.description,
                    status=TaskStatus.TODO,
                    priority=task.priority,
                    project=copy,
                    estimated_duration=(
                        task.estimated_duration
                    ),
                )

                # Les assignations ne sont pas copiées
                # sans validation : volontairement vides.

        return Response(
            ProjectSerializer(
                copy,
                context={"request": request}
            ).data,
            status=status.HTTP_201_CREATED
        )

    # --------------------------------------------------
    # DOCUMENTS
    # --------------------------------------------------

    @action(
        detail=True,
        methods=["get", "post"],
        url_path="documents"
    )
    def documents(self, request, pk=None):

        project = self.get_object()

        if request.method == "GET":

            return Response(
                ProjectDocumentSerializer(
                    project.documents.all(),
                    many=True
                ).data
            )

        uploaded = request.FILES.get("file")

        if not uploaded:

            return Response(
                {"error": "Aucun fichier fourni."},
                status=status.HTTP_400_BAD_REQUEST
            )

        doc = ProjectDocument.objects.create(
            project=project,
            name=(
                request.data.get("name")
                or uploaded.name
            ),
            file=uploaded,
            uploaded_by=request.user,
        )

        return Response(
            ProjectDocumentSerializer(doc).data,
            status=status.HTTP_201_CREATED
        )

    @action(
        detail=True,
        methods=["get", "delete"],
        url_path=r"documents/(?P<doc_id>\d+)"
    )
    def document_detail(self, request, pk=None, doc_id=None):

        project = self.get_object()

        try:

            doc = project.documents.get(pk=doc_id)

        except ProjectDocument.DoesNotExist:

            from django.http import Http404

            raise Http404("Document introuvable.")

        if request.method == "DELETE":

            doc.file.delete(save=False)

            doc.delete()

            return Response(status=status.HTTP_204_NO_CONTENT)

        from django.http import FileResponse

        return FileResponse(
            doc.file.open("rb"),
            as_attachment=True,
            filename=doc.name,
        )

    # --------------------------------------------------
    # COMMENTAIRES
    # --------------------------------------------------

    @action(
        detail=True,
        methods=["get", "post"],
        url_path="comments"
    )
    def comments(self, request, pk=None):

        project = self.get_object()

        if request.method == "GET":

            return Response(
                ProjectCommentSerializer(
                    project.comments.all(),
                    many=True
                ).data
            )

        content = (request.data.get("content") or "").strip()

        if not content:

            return Response(
                {"error": "Commentaire vide."},
                status=status.HTTP_400_BAD_REQUEST
            )

        comment = ProjectComment.objects.create(
            project=project,
            user=request.user,
            content=content,
        )

        # Prévenir les membres du projet

        watchers = {
            *project.members.all(),
            project.lead,
            project.user,
        }

        watchers.discard(None)

        watchers.discard(request.user)

        for member in watchers:

            create_notification(
                title="Commentaire sur un projet",
                message=(
                    f"{request.user.username} a commenté "
                    f"le projet « {project.name} »."
                ),
                recipient=member,
                sender=request.user,
                notification_type=NotificationType.INFO,
            )

        return Response(
            ProjectCommentSerializer(comment).data,
            status=status.HTTP_201_CREATED
        )


# ============================================================
# CATEGORIES
# ============================================================


class CategoryViewSet(viewsets.ModelViewSet):

    serializer_class = CategorySerializer
    permission_classes = [IsAuthenticated, HasCompanyAccess]

    def get_queryset(self):

        return _space_queryset(
            Category,
            self.request,
            "name"
        )

    def perform_create(self, serializer):

        company, _ = resolve_space(self.request)

        serializer.save(
            user=self.request.user,
            company=company
        )


# ============================================================
# GOALS
# ============================================================


class GoalViewSet(viewsets.ModelViewSet):

    serializer_class = GoalSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):

        return Goal.objects.filter(
            user=self.request.user
        ).order_by(
            "target_date"
        )

    def perform_create(self, serializer):

        serializer.save(
            user=self.request.user
        )


# ============================================================
# TAGS
# ============================================================


class TagViewSet(viewsets.ModelViewSet):

    serializer_class = TagSerializer
    permission_classes = [IsAuthenticated, HasCompanyAccess]

    def get_queryset(self):

        return _space_queryset(
            Tag,
            self.request,
            "name"
        )

    def perform_create(self, serializer):

        company, _ = resolve_space(self.request)

        serializer.save(
            user=self.request.user,
            company=company
        )


# ============================================================
# TASKS
# ============================================================


class TaskViewSet(viewsets.ModelViewSet):

    serializer_class = TaskSerializer
    permission_classes = [IsAuthenticated, HasCompanyAccess]

    def get_queryset(self):

        user = self.request.user

        company, ok = resolve_space(self.request)

        if not ok:

            return Task.objects.none()

        if company is None:

            queryset = Task.objects.filter(
                company__isnull=True,
                user=user,
                is_deleted=False
            )

        elif is_org_admin(user, company):

            queryset = Task.objects.filter(
                company=company,
                is_deleted=False
            )

        else:

            # Employé : ses tâches assignées, celles qu'il a
            # créées, et toutes les tâches des projets dont
            # il est responsable ou membre

            queryset = Task.objects.filter(
                Q(assigned_to=user)
                | Q(user=user)
                | Q(project__lead=user)
                | Q(project__members=user),
                company=company,
                is_deleted=False
            ).distinct()

        # Archives

        archived = self.request.query_params.get("archived", "false")

        if archived.lower() == "true":

            queryset = queryset.filter(
                is_archived=True
            )

        else:

            queryset = queryset.filter(
                is_archived=False
            )

        # Statut

        status_filter = self.request.query_params.get("status")

        if status_filter:

            queryset = queryset.filter(
                status=status_filter
            )

        # Priorité

        priority = self.request.query_params.get("priority")

        if priority:

            queryset = queryset.filter(
                priority=priority
            )

        # Favoris

        favorite = self.request.query_params.get("favorite")

        if favorite == "true":

            queryset = queryset.filter(
                is_favorite=True
            )

        # Projet

        project = self.request.query_params.get("project")

        if project:

            queryset = queryset.filter(
                project_id=project
            )

        # Employé assigné

        assigned = self.request.query_params.get("assigned")

        if assigned:

            queryset = queryset.filter(
                assigned_to_id=assigned
            )

        # Retard

        overdue = self.request.query_params.get("overdue")

        if overdue == "true":

            queryset = [
                task for task in queryset
                if task.is_overdue
            ]

        return queryset.order_by(
            "position",
            "-created_at"
        )

    def get_object(self):

        obj = super().get_object()

        from .permissions import task_is_accessible

        if not task_is_accessible(obj, self.request.user):

            from django.http import Http404

            raise Http404("Tâche introuvable.")

        return obj

    def create(self, request, *args, **kwargs):

        _, ok = resolve_space(request)

        if not ok:

            return Response(
                {"error": "Espace inaccessible."},
                status=status.HTTP_403_FORBIDDEN
            )

        return super().create(request, *args, **kwargs)

    @transaction.atomic
    def perform_create(self, serializer):

        company, _ = resolve_space(self.request)

        task = serializer.save(
            user=self.request.user,
            company=company
        )

        if company is not None:

            notify_task_assigned(
                task,
                self.request.user
            )

    @transaction.atomic
    def perform_update(self, serializer):

        task = self.get_object()

        previous_status = task.status

        previous_values = {
            f: getattr(task, f)
            for f in _TRACKED_FIELDS
        }

        previous_assigned = set(
            task.assigned_to.values_list("pk", flat=True)
        )

        task = serializer.save()

        # Nouvelles assignations

        new_assignees = task.assigned_to.exclude(
            pk__in=previous_assigned
        )

        notify_task_assigned(
            task,
            self.request.user,
            new_assignees
        )

        # Désassignations

        removed_assignees = User.objects.filter(
            pk__in=previous_assigned
        ).exclude(
            pk__in=task.assigned_to.values_list("pk", flat=True)
        )

        notify_task_unassigned(
            task,
            self.request.user,
            removed_assignees
        )

        # Champs suivis modifiés

        changed_fields = [
            f
            for f in _TRACKED_FIELDS
            if getattr(task, f) != previous_values[f]
        ]

        notify_task_updated(
            task,
            self.request.user,
            changed_fields
        )

        # Changement de statut

        if task.status != previous_status:

            notify_status_change(
                task,
                previous_status,
                self.request.user
            )

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):

        task = self.get_object()

        previous_status = task.status

        task.status = TaskStatus.DONE
        task.progress = 100
        task.completed_at = timezone.now()
        task.save()

        notify_status_change(
            task,
            previous_status,
            request.user
        )

        return Response({
            "message": "Tâche terminée.",
            "task": TaskSerializer(task).data,
            "ask_archive": True,
        })

    @action(detail=True, methods=["post"])
    def favorite(self, request, pk=None):

        task = self.get_object()

        task.is_favorite = not task.is_favorite
        task.save(update_fields=["is_favorite"])

        return Response(TaskSerializer(task).data)

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):

        task = self.get_object()

        duration = request.data.get("duration")

        task.archive(duration)

        return Response({
            "message": "Tâche archivée."
        })

    @action(detail=True, methods=["post"])
    def restore(self, request, pk=None):

        task = self.get_object()

        task.restore()

        return Response({
            "message": "Tâche restaurée."
        })

    @action(detail=False, methods=["get"])
    def archived(self, request):

        company, _ = resolve_space(request)

        tasks = Task.objects.filter(
            company=company,
            user=request.user,
            is_archived=True,
            is_deleted=False
        ).order_by("-archived_at")

        serializer = self.get_serializer(tasks, many=True)

        return Response(serializer.data)

    def destroy(self, request, *args, **kwargs):

        task = self.get_object()

        task.soft_delete()

        return Response(
            {"message": "Tâche déplacée dans la corbeille."},
            status=status.HTTP_200_OK
        )


# ============================================================
# NOTIFICATIONS
# ============================================================


class NotificationViewSet(viewsets.ModelViewSet):

    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):

        return Notification.objects.filter(
            user=self.request.user
        ).order_by(
            "-created_at"
        )

    def perform_create(self, serializer):

        serializer.save(
            user=self.request.user
        )

    @action(
        detail=True,
        methods=["post"]
    )
    def read(self, request, pk=None):

        notification = self.get_object()

        notification.is_read = True

        notification.save(
            update_fields=[
                "is_read"
            ]
        )

        return Response({
            "message": "Notification marquée comme lue."
        })

    @action(
        detail=False,
        methods=["post"]
    )
    def read_all(self, request):

        updated = Notification.objects.filter(
            user=request.user,
            is_read=False
        ).update(
            is_read=True
        )

        return Response({
            "message": f"{updated} notification(s) lue(s)."
        })


# ============================================================
# COMMENTS
# ============================================================


class CommentViewSet(viewsets.ModelViewSet):

    serializer_class = CommentSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):

        return Comment.objects.filter(
            user=self.request.user
        ).order_by(
            "-created_at"
        )

    def perform_create(self, serializer):

        serializer.save(
            user=self.request.user
        )


# ============================================================
# REGISTER
# ============================================================


class RegisterView(APIView):

    permission_classes = [AllowAny]

    def post(self, request):

        username = request.data.get("username")
        password = request.data.get("password")
        password_confirmation = request.data.get("password_confirmation")
        email = request.data.get("email", "")
        company_name = request.data.get("company_name")
        company_id = request.data.get("company_id")

        if not username or not password:

            return Response(
                {"error": "Username et mot de passe obligatoires."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if password_confirmation:

            if password != password_confirmation:

                return Response(
                    {"error": "Les mots de passe ne correspondent pas."},
                    status=status.HTTP_400_BAD_REQUEST
                )

        if User.objects.filter(username=username).exists():

            return Response(
                {"error": "Cet utilisateur existe déjà."},
                status=status.HTTP_400_BAD_REQUEST
            )

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password
        )

        company = None
        is_admin = False
        title = request.data.get("title", "")

        # Création d'organisation (optionnel)

        if company_name:

            company = Company.objects.create(
                name=company_name,
                description=request.data.get("company_description", ""),
                kind=request.data.get("company_kind", "organization"),
                owner=user
            )

            is_admin = True
            title = title or "Administrateur"

        # Rattachement par code d'invitation (optionnel)

        elif request.data.get("invite_code"):

            try:

                company = Company.objects.get(
                    invite_code=request.data["invite_code"].strip().upper()
                )

            except Company.DoesNotExist:

                return Response(
                    {"error": "Code d'invitation invalide."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            title = title or "Membre"

        elif company_id:

            try:

                company = Company.objects.get(id=company_id)

            except Company.DoesNotExist:

                return Response(
                    {"error": "Organisation introuvable."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            title = title or "Membre"

        UserProfile.objects.create(
            user=user,
            company=company,
            role=(
                UserRole.CEO if is_admin
                else UserRole.EMPLOYEE
            ),
            is_admin=is_admin,
            title=title or "Membre"
        )

        if company:

            CompanyMember.objects.update_or_create(
                company=company,
                user=user,
                defaults={
                    "is_admin": is_admin,
                    "title": title or "Membre",
                },
            )

        return Response(
            {
                "message": "Compte créé avec succès.",
                "user_id": user.id,
                "username": user.username,
                "company_id": company.id if company else None,
            },
            status=status.HTTP_201_CREATED
        )




# ============================================================
# ESPACES UTILISATEUR (/api/me/)
# ============================================================


class MeAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        user = request.user

        profile = getattr(user, "profile", None)

        spaces = [{
            "id": "personal",
            "type": "personal",
            "name": "Espace personnel",
            "is_admin": True,
        }]

        company_ids = set(
            Company.objects.filter(
                Q(owner=user)
                | Q(memberships__user=user)
                | Q(employees__user=user)
            ).values_list("id", flat=True)
        )

        company_ids.update(
            CompanyMember.objects.filter(
                user=user
            ).values_list("company_id", flat=True)
        )

        companies = Company.objects.filter(
            id__in=company_ids
        )

        for company in companies:

            membership = get_company_membership(user, company)
            profile = getattr(user, "profile", None)

            title = membership.title if membership else (profile.title if profile and profile.company_id == company.id else "")
            spaces.append({
                "id": company.id,
                "type": "organization",
                "name": company.name,
                "kind": company.kind,
                "title": title,
                "is_admin": is_org_admin(user, company),
                "invite_code": (
                    company.invite_code
                    if is_org_admin(user, company)
                    else None
                ),
            })

        return Response({
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "title": profile.title if profile else "",
            "is_admin": any(
                space.get("type") == "organization" and space.get("is_admin")
                for space in spaces
            ),
            "company_id": (
                profile.company_id
                if profile and profile.company_id
                else CompanyMember.objects.filter(user=user)
                .values_list("company_id", flat=True)
                .first()
            ),
            "spaces": spaces,
        })


# ============================================================
# DASHBOARD API
# ============================================================


class DashboardAPIView(APIView):

    permission_classes = [IsAuthenticated, HasCompanyAccess]

    def get(self, request):

        user = request.user

        company, ok = resolve_space(request)

        if not ok:

            return Response(
                {"error": "Espace inaccessible."},
                status=status.HTTP_403_FORBIDDEN
            )

        is_user_ceo = (
            company is None
            or is_org_admin(user, company)
        )

        base_tasks = _scoped_tasks(request)

        active_tasks = base_tasks.filter(
            is_archived=False
        )

        stats = {
            "total_tasks": active_tasks.count(),
            "todo_tasks": active_tasks.filter(
                status=TaskStatus.TODO
            ).count(),
            "in_progress_tasks": active_tasks.filter(
                status=TaskStatus.IN_PROGRESS
            ).count(),
            "review_tasks": active_tasks.filter(
                status=TaskStatus.REVIEW
            ).count(),
            "done_tasks": active_tasks.filter(
                status=TaskStatus.DONE
            ).count(),
            "overdue_tasks": sum(
                1 for task in active_tasks if task.is_overdue
            ),
            "archived_tasks": base_tasks.filter(
                is_archived=True
            ).count(),
            "favorite_tasks": active_tasks.filter(
                is_favorite=True
            ).count(),
            "average_progress": active_tasks.aggregate(
                avg=Avg("progress")
            )["avg"] or 0,
        }

        # Statistiques par employé (PDG uniquement)

        employees_stats = []

        if is_user_ceo:

            employees = User.objects.filter(
                profile__company=company
            )

            for employee in employees:

                emp_tasks = Task.objects.filter(
                    company=company,
                    assigned_to=employee,
                    is_deleted=False,
                    is_archived=False
                )

                employees_stats.append({
                    "id": employee.id,
                    "username": employee.username,
                    "total": emp_tasks.count(),
                    "todo": emp_tasks.filter(
                        status=TaskStatus.TODO
                    ).count(),
                    "in_progress": emp_tasks.filter(
                        status=TaskStatus.IN_PROGRESS
                    ).count(),
                    "done": emp_tasks.filter(
                        status=TaskStatus.DONE
                    ).count(),
                    "overdue": sum(
                        1 for task in emp_tasks if task.is_overdue
                    ),
                })

        recent_tasks = active_tasks.order_by(
            "-updated_at"
        )[:5]

        # Échéances imminentes : uniquement J-1 (aujourd'hui ou demain),
        # hors tâches terminées. Les retards ont leur propre section.

        today = timezone.localdate()

        upcoming_tasks = active_tasks.filter(
            due_date__gte=today,
            due_date__lte=today + timedelta(days=1),
        ).exclude(
            status=TaskStatus.DONE
        ).order_by(
            "due_date"
        )[:5]

        # Projets de l'espace actif

        projects_qs = _space_queryset(
            Project, request
        ).exclude(
            status=ProjectStatus.ARCHIVED
        )

        project_stats = {
            "total": projects_qs.count(),
            "active": projects_qs.filter(
                status__in=[
                    ProjectStatus.READY,
                    ProjectStatus.IN_PROGRESS,
                ]
            ).count(),
            "preparation": projects_qs.filter(
                status__in=[
                    ProjectStatus.DRAFT,
                    ProjectStatus.PREPARATION,
                ]
            ).count(),
            "overdue": sum(
                1 for p in projects_qs if p.is_overdue
            ),
        }

        my_projects = projects_qs.filter(
            Q(lead=user)
            | Q(members=user)
            | Q(user=user)
        ).distinct()[:5]

        return Response({
            "stats": stats,
            "employees_stats": employees_stats,
            "project_stats": project_stats,
            "my_projects": ProjectSerializer(
                my_projects,
                many=True,
                context={"request": request}
            ).data,
            "recent_tasks": TaskSerializer(
                recent_tasks,
                many=True
            ).data,
            "upcoming_tasks": TaskSerializer(
                upcoming_tasks,
                many=True
            ).data,
            "is_ceo": is_user_ceo,
            "is_admin": is_user_ceo,
            "space": company.name if company else "personal",
            "company": (
                CompanySerializer(company).data
                if company else None
            ),
        })


# ============================================================
# KANBAN API
# ============================================================


class KanbanAPIView(APIView):

    permission_classes = [IsAuthenticated, HasCompanyAccess]

    def get(self, request):

        user = request.user

        _, ok = resolve_space(request)

        if not ok:

            return Response({
                "todo": [],
                "in_progress": [],
                "review": [],
                "done": [],
            })

        tasks = _scoped_tasks(request).filter(
            is_archived=False
        )

        tasks = tasks.order_by("position")

        return Response({
            "todo": TaskSerializer(
                tasks.filter(status=TaskStatus.TODO),
                many=True
            ).data,
            "in_progress": TaskSerializer(
                tasks.filter(status=TaskStatus.IN_PROGRESS),
                many=True
            ).data,
            "review": TaskSerializer(
                tasks.filter(status=TaskStatus.REVIEW),
                many=True
            ).data,
            "done": TaskSerializer(
                tasks.filter(status=TaskStatus.DONE),
                many=True
            ).data,
        })


# ============================================================
# MOVE TASK (DRAG & DROP)
# ============================================================


class MoveTaskAPIView(APIView):

    permission_classes = [IsAuthenticated, IsCEOOrTaskAssignee]

    def post(self, request, pk):

        task = _get_accessible_task(request, pk)

        if task is None:

            return Response(
                {"error": "Tâche introuvable."},
                status=status.HTTP_404_NOT_FOUND
            )

        new_status = request.data.get("status")
        position = request.data.get("position", 0)

        allowed_status = [
            TaskStatus.TODO,
            TaskStatus.IN_PROGRESS,
            TaskStatus.REVIEW,
            TaskStatus.DONE,
        ]

        if new_status not in allowed_status:

            return Response(
                {"error": "Statut invalide."},
                status=status.HTTP_400_BAD_REQUEST
            )

        previous_status = task.status

        task.status = new_status
        task.position = position

        if new_status == TaskStatus.DONE:

            task.progress = 100
            task.completed_at = timezone.now()

        else:

            task.completed_at = None

        task.save()

        if task.status != previous_status:

            notify_status_change(
                task,
                previous_status,
                request.user
            )

        return Response(
            TaskSerializer(task).data,
            status=status.HTTP_200_OK
        )


# ============================================================
# CALENDAR API
# ============================================================


class CalendarAPIView(APIView):

    permission_classes = [IsAuthenticated, HasCompanyAccess]

    def get(self, request):

        user = request.user

        _, ok = resolve_space(request)

        if not ok:

            return Response([])

        tasks = _scoped_tasks(request).filter(
            is_archived=False,
            due_date__isnull=False
        )

        tasks = tasks.order_by("due_date")

        events = []

        for task in tasks:

            events.append({
                "id": task.id,
                "title": task.title,
                "date": task.due_date,
                "time": task.due_time,
                "status": task.status,
                "priority": task.priority,
                "color": task.color,
                "project": task.project.name if task.project else None,
                "assigned_to": ", ".join(
                    u.username
                    for u in task.assigned_to.all()
                ),
            })

        return Response(events)


# ============================================================
# STATISTICS API
# ============================================================


class StatisticsAPIView(APIView):

    permission_classes = [IsAuthenticated, HasCompanyAccess]

    def get(self, request):

        user = request.user

        _, ok = resolve_space(request)

        if not ok:

            return Response({
                "projects": {},
                "tasks": {},
                "priority": {},
                "goals": {},
                "average_progress": 0,
            })

        tasks = _scoped_tasks(request)

        projects = _space_queryset(
            Project, request
        )

        active_tasks = tasks.filter(
            is_archived=False
        )

        archived_tasks = tasks.filter(
            is_archived=True
        )

        completed = active_tasks.filter(
            status=TaskStatus.DONE
        ).count()

        overdue = [
            task.id
            for task in active_tasks
            if task.is_overdue
        ]

        average_progress = active_tasks.aggregate(
            avg=Avg("progress")
        )["avg"] or 0

        goals = Goal.objects.filter(
            user=user
        )

        return Response({
            "projects": {
                "total": projects.count(),
                "active": projects.filter(
                    is_archived=False
                ).count(),
                "archived": projects.filter(
                    is_archived=True
                ).count(),
            },
            "tasks": {
                "total": active_tasks.count(),
                "todo": active_tasks.filter(
                    status=TaskStatus.TODO
                ).count(),
                "in_progress": active_tasks.filter(
                    status=TaskStatus.IN_PROGRESS
                ).count(),
                "review": active_tasks.filter(
                    status=TaskStatus.REVIEW
                ).count(),
                "done": completed,
                "archived": archived_tasks.count(),
                "favorites": active_tasks.filter(
                    is_favorite=True
                ).count(),
                "overdue": len(overdue),
            },
            "priority": {
                "low": active_tasks.filter(
                    priority=Priority.LOW
                ).count(),
                "medium": active_tasks.filter(
                    priority=Priority.MEDIUM
                ).count(),
                "high": active_tasks.filter(
                    priority=Priority.HIGH
                ).count(),
                "urgent": active_tasks.filter(
                    priority=Priority.URGENT
                ).count(),
            },
            "goals": {
                "total": goals.count(),
                "completed": goals.filter(
                    status=GoalStatus.COMPLETED
                ).count(),
            },
            "average_progress": round(average_progress),
        })


# ============================================================
# CORBEILLE (TRASH)
# ============================================================


class TrashAPIView(APIView):

    permission_classes = [IsAuthenticated, HasCompanyAccess]

    def get(self, request):

        tasks = _scoped_tasks(
            request, include_deleted=True
        ).order_by("-deleted_at")

        serializer = TaskSerializer(tasks, many=True)

        return Response(serializer.data)


# ============================================================
# RESTAURER UNE TACHE SUPPRIMEE
# ============================================================


class RestoreTaskAPIView(APIView):

    permission_classes = [IsAuthenticated, IsCEOOrTaskAssignee]

    def post(self, request, pk):

        task = _get_accessible_task(
            request, pk, deleted=True
        )

        if task is None:

            return Response(
                {"error": "Tâche introuvable dans la corbeille."},
                status=status.HTTP_404_NOT_FOUND
            )

        task.undelete()

        return Response({
            "message": "Tâche restaurée."
        })


# ============================================================
# SUPPRIMER DEFINITIVEMENT UNE TACHE
# ============================================================


class HardDeleteTaskAPIView(APIView):

    permission_classes = [IsAuthenticated, IsCEOOrTaskAssignee]

    def delete(self, request, pk):

        task = _get_accessible_task(
            request, pk, deleted=True
        )

        if task is None:

            return Response(
                {"error": "Tâche introuvable dans la corbeille."},
                status=status.HTTP_404_NOT_FOUND
            )

        task.delete()

        return Response(
            {"message": "Tâche supprimée définitivement."},
            status=status.HTTP_204_NO_CONTENT
        )


# ============================================================
# TOGGLE FAVORITE
# ============================================================


class ToggleFavoriteAPIView(APIView):

    permission_classes = [IsAuthenticated, IsCEOOrTaskAssignee]

    def post(self, request, pk):

        task = _get_accessible_task(request, pk)

        if task is None:

            return Response(
                {"error": "Tâche introuvable."},
                status=status.HTTP_404_NOT_FOUND
            )

        task.is_favorite = not task.is_favorite

        task.save(
            update_fields=["is_favorite"]
        )

        return Response({
            "message": "Favori modifié.",
            "is_favorite": task.is_favorite,
            "task": TaskSerializer(task).data
        })


# ============================================================
# NOTIFICATIONS NON LUES
# ============================================================


class UnreadNotificationsAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        notifications = Notification.objects.filter(
            user=request.user,
            is_read=False
        ).order_by(
            "-created_at"
        )

        serializer = NotificationSerializer(
            notifications,
            many=True
        )

        return Response(serializer.data)


# ============================================================
# MARQUER UNE NOTIFICATION COMME LUE
# ============================================================


class MarkNotificationReadAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):

        try:

            notification = Notification.objects.get(
                id=pk,
                user=request.user
            )

        except Notification.DoesNotExist:

            return Response(
                {"error": "Notification introuvable."},
                status=status.HTTP_404_NOT_FOUND
            )

        notification.is_read = True

        notification.save(
            update_fields=["is_read"]
        )

        return Response({
            "message": "Notification lue."
        })


# ============================================================
# MARQUER TOUTES LES NOTIFICATIONS COMME LUES
# ============================================================


class MarkAllNotificationsReadAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request):

        updated = Notification.objects.filter(
            user=request.user,
            is_read=False
        ).update(
            is_read=True
        )

        return Response({
            "message": f"{updated} notification(s) lue(s)."
        })
