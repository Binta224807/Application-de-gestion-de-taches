<script setup>
import { ref, computed, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";
import api from "../services/api";
import { isPersonal } from "../services/space";
import TaskForm from "../components/TaskForm.vue";
import {
    ArrowLeft, ClipboardList, CircleCheck, Hourglass,
    TriangleAlert, Star, CalendarDays, User, Trash2,
    Pencil, Copy, Archive, ArchiveRestore, Plus,
    FileText, Download, MessageSquare, Send, Upload,
    X, Users, Target, StickyNote, Gavel,
} from "lucide-vue-next";

const route = useRoute();
const router = useRouter();

const project = ref(null);
const tasks = ref([]);
const comments = ref([]);
const documents = ref([]);
const employees = ref([]);
const loading = ref(true);

const activeTab = ref("tasks");
const statusFilter = ref("");

const canManage = computed(() => !!project.value?.can_manage);

// ---------- Constantes ----------

const PSTATUS = {
    draft: "Brouillon",
    preparation: "En préparation",
    ready: "À démarrer",
    in_progress: "En cours",
    paused: "En pause",
    waiting: "En attente",
    done: "Terminé",
    archived: "Archivé",
};

const PSTATUS_COLORS = {
    draft: "#94a3b8",
    preparation: "#8b5cf6",
    ready: "#06b6d4",
    in_progress: "#3b82f6",
    paused: "#f59e0b",
    waiting: "#f97316",
    done: "#22c55e",
    archived: "#64748b",
};

const STATUS_LABELS = {
    todo: "À faire",
    in_progress: "En cours",
    review: "À vérifier",
    done: "Terminée",
};

const STATUS_COLORS = {
    todo: "#3b82f6",
    in_progress: "#d97706",
    review: "#8b5cf6",
    done: "#16a34a",
};

const PRIORITY_LABELS = {
    low: "Faible",
    medium: "Moyenne",
    high: "Élevée",
    urgent: "Urgente",
};

const TABS = [
    { key: "tasks", label: "Tâches" },
    { key: "docs", label: "Documents" },
    { key: "comments", label: "Commentaires" },
    { key: "notes", label: "Notes & décisions" },
];

// ---------- Chargement ----------

const pid = route.params.id;

const loadAll = async () => {
    try {
        loading.value = true;

        const [p, t, cm, dc] = await Promise.all([
            api.get(`projects/${pid}/`),
            api.get(`tasks/?project=${pid}`),
            api.get(`projects/${pid}/comments/`),
            api.get(`projects/${pid}/documents/`),
        ]);

        project.value = p.data;
        tasks.value = t.data;
        comments.value = cm.data;
        documents.value = dc.data;

        if (!isPersonal.value) {
            try {
                const e = await api.get("employees/");
                employees.value = e.data;
            } catch {
                employees.value = [];
            }
        }
    } catch (error) {
        console.error(error);
    } finally {
        loading.value = false;
    }
};

const reloadTasks = async () => {
    const t = await api.get(`tasks/?project=${pid}`);
    tasks.value = t.data;
    const p = await api.get(`projects/${pid}/`);
    project.value = p.data;
};

// ---------- Tâches ----------

const count = (s) => tasks.value.filter((t) => t.status === s).length;

const done = computed(() => count("done"));
const inProgress = computed(() => count("in_progress"));
const overdue = computed(() => tasks.value.filter((t) => t.is_overdue).length);

const progress = computed(() => {
    if (!tasks.value.length) return 0;
    return Math.round((done.value / tasks.value.length) * 100);
});

const filteredTasks = computed(() =>
    statusFilter.value
        ? tasks.value.filter((t) => t.status === statusFilter.value)
        : tasks.value
);

const goTask = (id) => router.push(`/tasks/${id}`);

const showTaskForm = ref(false);

// ---------- Édition ----------

const showEdit = ref(false);
const saving = ref(false);
const editError = ref("");
const edit = ref({});

const openEdit = () => {
    const p = project.value;
    edit.value = {
        name: p.name,
        description: p.description || "",
        objectives: p.objectives || "",
        notes: p.notes || "",
        decisions: p.decisions || "",
        category: p.category || "",
        department: p.department || "",
        status: p.status,
        priority: p.priority,
        planned_start: p.planned_start || "",
        start_date: p.start_date || "",
        deadline: p.deadline || "",
        lead_id: p.lead || "",
        member_ids: (p.members || []).map((m) => m.id),
        is_template: p.is_template || false,
    };
    editError.value = "";
    showEdit.value = true;
};

const toggleMember = (id) => {
    const i = edit.value.member_ids.indexOf(id);
    if (i === -1) edit.value.member_ids.push(id);
    else edit.value.member_ids.splice(i, 1);
};

const saveEdit = async () => {
    if (!edit.value.name.trim()) {
        editError.value = "Le nom est requis.";
        return;
    }

    try {
        saving.value = true;
        editError.value = "";

        const payload = {
            ...edit.value,
            lead_id: edit.value.lead_id || null,
            planned_start: edit.value.planned_start || null,
            start_date: edit.value.start_date || null,
            deadline: edit.value.deadline || null,
        };

        const { data } = await api.patch(
            `projects/${project.value.id}/`,
            payload
        );

        project.value = data;
        showEdit.value = false;
    } catch (error) {
        editError.value =
            error.response?.data?.detail ||
            "Erreur lors de l'enregistrement.";
    } finally {
        saving.value = false;
    }
};

// ---------- Statut rapide ----------

const setStatus = async (value) => {
    try {
        const { data } = await api.patch(
            `projects/${project.value.id}/`,
            { status: value }
        );
        project.value = data;
    } catch (error) {
        console.error(error);
    }
};

// ---------- Duplication ----------

const showDuplicate = ref(false);
const duplicating = ref(false);
const dup = ref({
    name: "",
    include_info: true,
    include_members: true,
    include_tasks: false,
});

const openDuplicate = () => {
    dup.value = {
        name: `${project.value.name} (copie)`,
        include_info: true,
        include_members: true,
        include_tasks: false,
    };
    showDuplicate.value = true;
};

const duplicateProject = async () => {
    try {
        duplicating.value = true;
        const { data } = await api.post(
            `projects/${project.value.id}/duplicate/`,
            dup.value
        );
        showDuplicate.value = false;
        router.push(`/projects/${data.id}`);
    } catch (error) {
        console.error(error);
    } finally {
        duplicating.value = false;
    }
};

// ---------- Archive / suppression ----------

const toggleArchive = async () => {
    const archiving = project.value.status !== "archived";
    const msg = archiving
        ? `Archiver le projet « ${project.value.name} » ? Il restera consultable dans la bibliothèque.`
        : `Restaurer le projet « ${project.value.name} » ?`;

    if (!confirm(msg)) return;

    try {
        const { data } = await api.patch(
            `projects/${project.value.id}/`,
            { status: archiving ? "archived" : "in_progress" }
        );
        project.value = data;
    } catch (error) {
        console.error(error);
    }
};

const deleteProject = async () => {
    const n = tasks.value.length;
    const info = n
        ? ` Ses ${n} tâche(s) seront conservées sans projet.`
        : "";

    if (!confirm(`Supprimer le projet « ${project.value.name} » ?${info}`)) {
        return;
    }

    try {
        await api.delete(`projects/${project.value.id}/`);
        router.push("/projects");
    } catch (error) {
        console.error("Erreur suppression projet :", error);
    }
};

// ---------- Documents ----------

const fileInput = ref(null);
const uploading = ref(false);

const pickFile = () => fileInput.value?.click();

const uploadDoc = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    try {
        uploading.value = true;
        const fd = new FormData();
        fd.append("file", file);
        fd.append("name", file.name);

        const { data } = await api.post(
            `projects/${project.value.id}/documents/`,
            fd,
            { headers: { "Content-Type": "multipart/form-data" } }
        );
        documents.value.unshift(data);
    } catch (error) {
        console.error("Upload :", error);
    } finally {
        uploading.value = false;
    }
};

const downloadDoc = async (doc) => {
    try {
        const { data } = await api.get(
            `projects/${project.value.id}/documents/${doc.id}/`,
            { responseType: "blob" }
        );
        const url = URL.createObjectURL(data);
        const a = document.createElement("a");
        a.href = url;
        a.download = doc.name;
        a.click();
        URL.revokeObjectURL(url);
    } catch (error) {
        console.error("Download :", error);
    }
};

const deleteDoc = async (doc) => {
    if (!confirm(`Supprimer « ${doc.name} » ?`)) return;
    try {
        await api.delete(
            `projects/${project.value.id}/documents/${doc.id}/`
        );
        documents.value = documents.value.filter((d) => d.id !== doc.id);
    } catch (error) {
        console.error(error);
    }
};

const fmtSize = (bytes) => {
    if (!bytes) return "";
    if (bytes < 1024) return `${bytes} o`;
    if (bytes < 1048576) return `${(bytes / 1024).toFixed(0)} Ko`;
    return `${(bytes / 1048576).toFixed(1)} Mo`;
};

// ---------- Commentaires ----------

const newComment = ref("");
const sendingComment = ref(false);

const sendComment = async () => {
    const content = newComment.value.trim();
    if (!content) return;

    try {
        sendingComment.value = true;
        const { data } = await api.post(
            `projects/${project.value.id}/comments/`,
            { content }
        );
        comments.value.push(data);
        newComment.value = "";
    } catch (error) {
        console.error(error);
    } finally {
        sendingComment.value = false;
    }
};

// ---------- Helpers ----------

const fmtDate = (d) =>
    d
        ? new Date(d).toLocaleDateString("fr-FR", {
              day: "numeric",
              month: "short",
              year: "numeric",
          })
        : null;

const fmtDateTime = (d) =>
    d
        ? new Date(d).toLocaleDateString("fr-FR", {
              day: "numeric",
              month: "short",
              hour: "2-digit",
              minute: "2-digit",
          })
        : null;

onMounted(loadAll);
</script>

<template>
<div class="project-page">

    <button class="back-btn" @click="router.push('/projects')">
        <ArrowLeft :size="15" /> Bibliothèque
    </button>


    <div v-if="loading" class="loading">
        <div class="loading-dots"><span></span><span></span><span></span></div>
    </div>


    <template v-else-if="project">

        <!-- HEADER -->
        <header class="project-header anim-fade-up">

            <div class="project-title">

                <span
                    class="project-icon"
                    :style="{ background: (project.color || '#6366f1') + '22' }"
                >
                    {{ project.icon || "📁" }}
                </span>

                <div>
                    <h1>{{ project.name }}</h1>
                    <p>{{ project.description || "Aucune description" }}</p>

                    <div class="header-badges">
                        <span
                            class="status-badge"
                            :style="{
                                color: PSTATUS_COLORS[project.status],
                                background: PSTATUS_COLORS[project.status] + '1f',
                            }"
                        >
                            {{ PSTATUS[project.status] || project.status }}
                        </span>
                        <span v-if="project.is_overdue" class="overdue-badge">
                            <TriangleAlert :size="11" /> En retard
                        </span>
                        <span v-if="project.is_favorite" class="favorite">
                            <Star :size="12" /> Favori
                        </span>
                        <span class="id-chip">#{{ project.id }}</span>
                    </div>
                </div>

            </div>

            <div class="header-side">

                <select
                    v-if="canManage"
                    class="status-select"
                    :value="project.status"
                    @change="setStatus($event.target.value)"
                    title="Changer le statut"
                >
                    <option
                        v-for="(label, key) in PSTATUS"
                        :key="key"
                        :value="key"
                    >
                        {{ label }}
                    </option>
                </select>

                <button
                    v-if="canManage"
                    class="action-btn"
                    title="Modifier la fiche"
                    @click="openEdit"
                >
                    <Pencil :size="14" /> Modifier
                </button>

                <button
                    v-if="canManage"
                    class="action-btn"
                    title="Dupliquer le projet"
                    @click="openDuplicate"
                >
                    <Copy :size="14" /> Dupliquer
                </button>

                <button
                    v-if="canManage"
                    class="action-btn"
                    :title="project.status === 'archived' ? 'Restaurer' : 'Archiver'"
                    @click="toggleArchive"
                >
                    <ArchiveRestore v-if="project.status === 'archived'" :size="14" />
                    <Archive v-else :size="14" />
                    {{ project.status === "archived" ? "Restaurer" : "Archiver" }}
                </button>

                <button
                    v-if="canManage"
                    class="delete-btn"
                    @click="deleteProject"
                >
                    <Trash2 :size="14" /> Supprimer
                </button>

            </div>

        </header>


        <!-- INFORMATIONS -->
        <section class="info-card anim-fade-up">

            <div class="info-grid">

                <div class="info-item">
                    <span class="info-label">Responsable</span>
                    <strong>{{ project.lead_username || "—" }}</strong>
                </div>

                <div class="info-item">
                    <span class="info-label">Département</span>
                    <strong>{{ project.department || "—" }}</strong>
                </div>

                <div class="info-item">
                    <span class="info-label">Catégorie</span>
                    <strong>{{ project.category || "—" }}</strong>
                </div>

                <div class="info-item">
                    <span class="info-label">Priorité</span>
                    <strong>{{ PRIORITY_LABELS[project.priority] || "—" }}</strong>
                </div>

                <div class="info-item">
                    <span class="info-label">Créé le</span>
                    <strong>{{ fmtDate(project.created_at) }}</strong>
                </div>

                <div class="info-item">
                    <span class="info-label">Début prévu</span>
                    <strong>{{ fmtDate(project.planned_start) || "—" }}</strong>
                </div>

                <div class="info-item">
                    <span class="info-label">Début effectif</span>
                    <strong>{{ fmtDate(project.start_date) || "—" }}</strong>
                </div>

                <div class="info-item">
                    <span class="info-label">Date limite</span>
                    <strong>{{ fmtDate(project.deadline) || "—" }}</strong>
                </div>

                <div class="info-item">
                    <span class="info-label">Clôturé le</span>
                    <strong>{{ fmtDate(project.closed_at) || "—" }}</strong>
                </div>

                <div class="info-item members-item">
                    <span class="info-label">Membres</span>
                    <div v-if="project.members?.length" class="members-row">
                        <span
                            v-for="m in project.members"
                            :key="m.id"
                            class="member-chip"
                        >
                            {{ m.username }}
                        </span>
                    </div>
                    <strong v-else>—</strong>
                </div>

            </div>

        </section>


        <!-- PROGRESSION -->
        <section class="progress-card anim-fade-up">

            <div class="progress-top">
                <h2>Progression du projet</h2>
                <strong
                    class="progress-pct"
                    :style="{ color: project.color || 'var(--accent)' }"
                >
                    {{ progress }}%
                </strong>
            </div>

            <div class="progress-bar">
                <span
                    class="progress-fill"
                    :style="{
                        width: progress + '%',
                        background: project.color || 'var(--accent)',
                    }"
                />
            </div>

            <div class="progress-legend">
                {{ done }}/{{ tasks.length }} tâches terminées
            </div>

            <div class="mini-stats stagger">

                <div class="mini-stat">
                    <ClipboardList :size="15" />
                    <strong>{{ tasks.length }}</strong>
                    <span>Total</span>
                </div>

                <div class="mini-stat done">
                    <CircleCheck :size="15" />
                    <strong>{{ done }}</strong>
                    <span>Terminées</span>
                </div>

                <div class="mini-stat running">
                    <Hourglass :size="15" />
                    <strong>{{ inProgress }}</strong>
                    <span>En cours</span>
                </div>

                <div class="mini-stat late">
                    <TriangleAlert :size="15" />
                    <strong>{{ overdue }}</strong>
                    <span>En retard</span>
                </div>

            </div>

        </section>


        <!-- ONGLETS -->
        <div class="detail-tabs">
            <button
                v-for="t in TABS"
                :key="t.key"
                :class="{ active: activeTab === t.key }"
                @click="activeTab = t.key"
            >
                {{ t.label }}
                <span
                    v-if="t.key === 'tasks'"
                    class="tab-count"
                >{{ tasks.length }}</span>
                <span
                    v-if="t.key === 'docs'"
                    class="tab-count"
                >{{ documents.length }}</span>
                <span
                    v-if="t.key === 'comments'"
                    class="tab-count"
                >{{ comments.length }}</span>
            </button>
        </div>


        <!-- === ONGLET TÂCHES === -->
        <div v-show="activeTab === 'tasks'">

            <div class="tab-toolbar">
                <div class="status-filters">
                    <button
                        :class="{ active: statusFilter === '' }"
                        @click="statusFilter = ''"
                    >
                        Toutes ({{ tasks.length }})
                    </button>
                    <button
                        v-for="(label, key) in STATUS_LABELS"
                        :key="key"
                        :class="{ active: statusFilter === key }"
                        @click="statusFilter = key"
                    >
                        {{ label }} ({{ count(key) }})
                    </button>
                </div>

                <button class="mini-btn" @click="showTaskForm = true">
                    <Plus :size="14" /> Nouvelle tâche
                </button>
            </div>

            <div v-if="filteredTasks.length" class="task-list">

                <button
                    v-for="task in filteredTasks"
                    :key="task.id"
                    class="task-row"
                    @click="goTask(task.id)"
                >
                    <span
                        class="status-dot"
                        :style="{ background: STATUS_COLORS[task.status] }"
                    />

                    <span class="task-name">{{ task.title }}</span>

                    <span
                        v-if="task.assigned_to?.length"
                        class="task-meta"
                    >
                        <User :size="12" />
                        {{ task.assigned_to.map(u => u.username).join(", ") }}
                    </span>

                    <span v-if="task.due_date" class="task-meta">
                        <CalendarDays :size="12" /> {{ task.due_date }}
                    </span>

                    <span class="task-priority">{{ PRIORITY_LABELS[task.priority] }}</span>

                    <span
                        class="status-chip"
                        :style="{
                            color: STATUS_COLORS[task.status],
                            background: STATUS_COLORS[task.status] + '1f',
                        }"
                    >
                        {{ STATUS_LABELS[task.status] || task.status }}
                    </span>

                    <div class="task-progress">
                        <span
                            :style="{
                                width: (task.progress || 0) + '%',
                                background: STATUS_COLORS[task.status],
                            }"
                        />
                    </div>

                </button>

            </div>

            <div v-else class="empty">
                Aucune tâche{{ statusFilter ? " avec ce statut" : "" }} dans ce projet.
            </div>
        </div>


        <!-- === ONGLET DOCUMENTS === -->
        <div v-show="activeTab === 'docs'">

            <input
                ref="fileInput"
                type="file"
                hidden
                @change="uploadDoc"
            />

            <div class="tab-toolbar">
                <p class="tab-hint">
                    Cahiers des charges, rapports, livrables…
                </p>
                <button
                    v-if="canManage"
                    class="mini-btn"
                    :disabled="uploading"
                    @click="pickFile"
                >
                    <Upload :size="14" />
                    {{ uploading ? "Envoi..." : "Ajouter un fichier" }}
                </button>
            </div>

            <div v-if="documents.length" class="doc-list">

                <div
                    v-for="doc in documents"
                    :key="doc.id"
                    class="doc-row"
                >
                    <FileText :size="18" class="doc-icon" />

                    <div class="doc-info">
                        <strong>{{ doc.name }}</strong>
                        <small>
                            {{ fmtSize(doc.file_size) }}
                            · par {{ doc.uploaded_by_username || "—" }}
                            · {{ fmtDateTime(doc.created_at) }}
                        </small>
                    </div>

                    <button
                        class="doc-action"
                        title="Télécharger"
                        @click="downloadDoc(doc)"
                    >
                        <Download :size="15" />
                    </button>

                    <button
                        v-if="canManage"
                        class="doc-action danger"
                        title="Supprimer"
                        @click="deleteDoc(doc)"
                    >
                        <Trash2 :size="15" />
                    </button>
                </div>

            </div>

            <div v-else class="empty">
                Aucun document associé à ce projet.
            </div>
        </div>


        <!-- === ONGLET COMMENTAIRES === -->
        <div v-show="activeTab === 'comments'">

            <div v-if="comments.length" class="comment-list">

                <div
                    v-for="c in comments"
                    :key="c.id"
                    class="comment-row"
                >
                    <span class="comment-avatar">
                        {{ (c.username || "?")[0].toUpperCase() }}
                    </span>
                    <div class="comment-body">
                        <div class="comment-head">
                            <strong>{{ c.username }}</strong>
                            <small>{{ fmtDateTime(c.created_at) }}</small>
                        </div>
                        <p>{{ c.content }}</p>
                    </div>
                </div>

            </div>

            <div v-else class="empty">
                <MessageSquare :size="32" />
                Aucun commentaire pour le moment.
            </div>

            <div class="comment-input">
                <input
                    v-model="newComment"
                    type="text"
                    placeholder="Écrire un commentaire…"
                    @keyup.enter="sendComment"
                />
                <button
                    class="mini-btn"
                    :disabled="sendingComment || !newComment.trim()"
                    @click="sendComment"
                >
                    <Send :size="14" /> Envoyer
                </button>
            </div>
        </div>


        <!-- === ONGLET NOTES === -->
        <div v-show="activeTab === 'notes'" class="notes-grid">

            <div class="note-card">
                <h3><Target :size="15" /> Objectifs</h3>
                <p>{{ project.objectives || "Non renseignés." }}</p>
            </div>

            <div class="note-card">
                <h3><StickyNote :size="15" /> Notes</h3>
                <p>{{ project.notes || "Aucune note." }}</p>
            </div>

            <div class="note-card">
                <h3><Gavel :size="15" /> Décisions importantes</h3>
                <p>{{ project.decisions || "Aucune décision consignée." }}</p>
            </div>

        </div>

    </template>


    <div v-else class="empty">Projet introuvable.</div>


    <!-- MODALE ÉDITION -->
    <Transition name="modal">
        <div
            v-if="showEdit"
            class="modal-overlay"
            @click.self="showEdit = false"
        >
            <div class="project-modal anim-pop">

                <div class="modal-head">
                    <h2>Modifier le projet</h2>
                    <button class="close-btn" @click="showEdit = false">
                        <X :size="17" />
                    </button>
                </div>

                <label class="field">
                    <span>Nom *</span>
                    <input v-model="edit.name" type="text" maxlength="150" />
                </label>

                <label class="field">
                    <span>Description</span>
                    <textarea v-model="edit.description" rows="2" />
                </label>

                <label class="field">
                    <span>Objectifs</span>
                    <textarea v-model="edit.objectives" rows="2" />
                </label>

                <div class="field-2col">
                    <label class="field">
                        <span>Catégorie</span>
                        <input v-model="edit.category" type="text" placeholder="Ex : Marketing" />
                    </label>
                    <label class="field">
                        <span>Département</span>
                        <input v-model="edit.department" type="text" placeholder="Ex : Tech" />
                    </label>
                </div>

                <div class="field-2col">
                    <label class="field">
                        <span>Statut</span>
                        <select v-model="edit.status">
                            <option v-for="(l, k) in PSTATUS" :key="k" :value="k">
                                {{ l }}
                            </option>
                        </select>
                    </label>
                    <label class="field">
                        <span>Priorité</span>
                        <select v-model="edit.priority">
                            <option v-for="(l, k) in PRIORITY_LABELS" :key="k" :value="k">
                                {{ l }}
                            </option>
                        </select>
                    </label>
                </div>

                <div class="field-2col">
                    <label class="field">
                        <span>Début prévu</span>
                        <input v-model="edit.planned_start" type="date" />
                    </label>
                    <label class="field">
                        <span>Début effectif</span>
                        <input v-model="edit.start_date" type="date" />
                    </label>
                </div>

                <label class="field">
                    <span>Date limite</span>
                    <input v-model="edit.deadline" type="date" />
                </label>

                <template v-if="!isPersonal && employees.length">
                    <label class="field">
                        <span>Responsable du projet</span>
                        <select v-model="edit.lead_id">
                            <option value="">— Aucun —</option>
                            <option
                                v-for="e in employees"
                                :key="e.id"
                                :value="e.id"
                            >
                                {{ e.username }}
                            </option>
                        </select>
                    </label>

                    <div class="field">
                        <span><Users :size="12" /> Membres associés</span>
                        <div class="member-select">
                            <button
                                v-for="e in employees"
                                :key="e.id"
                                type="button"
                                class="member-option"
                                :class="{ selected: edit.member_ids.includes(e.id) }"
                                @click="toggleMember(e.id)"
                            >
                                {{ e.username }}
                            </button>
                        </div>
                    </div>
                </template>

                <label class="field">
                    <span>Notes</span>
                    <textarea v-model="edit.notes" rows="2" />
                </label>

                <label class="field">
                    <span>Décisions importantes</span>
                    <textarea v-model="edit.decisions" rows="2" />
                </label>

                <label class="check-field">
                    <input v-model="edit.is_template" type="checkbox" />
                    <span>Enregistrer comme modèle réutilisable</span>
                </label>

                <p v-if="editError" class="form-error">{{ editError }}</p>

                <div class="modal-actions">
                    <button class="btn-cancel" @click="showEdit = false">
                        Annuler
                    </button>
                    <button
                        class="btn-create"
                        :disabled="saving"
                        @click="saveEdit"
                    >
                        {{ saving ? "Enregistrement..." : "Enregistrer" }}
                    </button>
                </div>

            </div>
        </div>
    </Transition>


    <!-- MODALE DUPLICATION -->
    <Transition name="modal">
        <div
            v-if="showDuplicate"
            class="modal-overlay"
            @click.self="showDuplicate = false"
        >
            <div class="project-modal anim-pop">

                <div class="modal-head">
                    <h2>Dupliquer le projet</h2>
                    <button class="close-btn" @click="showDuplicate = false">
                        <X :size="17" />
                    </button>
                </div>

                <label class="field">
                    <span>Nom de la copie</span>
                    <input v-model="dup.name" type="text" maxlength="150" />
                </label>

                <label class="check-field">
                    <input v-model="dup.include_info" type="checkbox" />
                    <span>Reprendre les informations (description, objectifs, notes, décisions)</span>
                </label>

                <label class="check-field">
                    <input v-model="dup.include_members" type="checkbox" />
                    <span>Reprendre le responsable et les membres</span>
                </label>

                <label class="check-field">
                    <input v-model="dup.include_tasks" type="checkbox" />
                    <span>Reprendre les tâches (remises « à faire », sans assignation)</span>
                </label>

                <div class="modal-actions">
                    <button class="btn-cancel" @click="showDuplicate = false">
                        Annuler
                    </button>
                    <button
                        class="btn-create"
                        :disabled="duplicating"
                        @click="duplicateProject"
                    >
                        {{ duplicating ? "Duplication..." : "Dupliquer" }}
                    </button>
                </div>

            </div>
        </div>
    </Transition>


    <!-- FORMULAIRE TÂCHE -->
    <Transition name="modal">
        <TaskForm
            v-if="showTaskForm"
            :default-project="project?.id"
            @close="showTaskForm = false"
            @saved="showTaskForm = false; reloadTasks()"
        />
    </Transition>

</div>
</template>

<style scoped>
.project-page {
    min-height: 100vh;
    padding: 32px;
    background: transparent;
    color: var(--text);
}

.back-btn {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    background: none;
    border: none;
    color: var(--text);
    font-family: inherit;
    font-size: 14px;
    cursor: pointer;
    padding: 0;
    margin-bottom: 22px;
    transition: color 0.2s;
}

.back-btn:hover {
    color: var(--text-h);
}

.loading {
    height: 300px;
    display: flex;
    align-items: center;
    justify-content: center;
}

/* HEADER */

.project-header {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 16px;
    margin-bottom: 18px;
    flex-wrap: wrap;
}

.project-title {
    display: flex;
    align-items: flex-start;
    gap: 16px;
    min-width: 0;
}

.project-icon {
    width: 56px;
    height: 56px;
    border-radius: 16px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 26px;
    flex-shrink: 0;
}

.project-title h1 {
    font-family: var(--display);
    font-size: 26px;
    color: var(--text-h);
    margin: 0;
}

.project-title p {
    margin: 4px 0 0;
    font-size: 13px;
}

.header-badges {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
    margin-top: 10px;
}

.status-badge {
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    padding: 5px 12px;
    border-radius: 999px;
}

.overdue-badge {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    padding: 5px 12px;
    border-radius: 999px;
    color: var(--danger);
    background: rgba(239, 68, 68, 0.12);
}

.favorite {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    color: var(--warning);
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    background: rgba(245, 158, 11, 0.12);
    padding: 5px 12px;
    border-radius: 999px;
}

.id-chip {
    font-size: 10px;
    color: var(--text);
    background: var(--surface-2);
    border: 1px solid var(--border);
    padding: 5px 10px;
    border-radius: 999px;
}

.header-side {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
}

.status-select {
    padding: 9px 12px;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--surface);
    color: var(--text-h);
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    outline: none;
}

.action-btn {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--surface);
    color: var(--text-h);
    font-family: inherit;
    font-size: 12px;
    font-weight: 700;
    padding: 9px 14px;
    cursor: pointer;
    transition: 0.2s;
}

.action-btn:hover {
    border-color: var(--accent-border);
    color: var(--accent);
}

.delete-btn {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    border: 1px solid rgba(239, 68, 68, 0.35);
    border-radius: 10px;
    background: rgba(239, 68, 68, 0.1);
    color: var(--danger);
    font-family: inherit;
    font-size: 12px;
    font-weight: 700;
    padding: 9px 14px;
    cursor: pointer;
    transition: 0.2s;
}

.delete-btn:hover {
    background: var(--danger);
    color: white;
}

/* INFOS */

.info-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-l);
    padding: 20px 24px;
    margin-bottom: 18px;
}

.info-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 16px;
}

.info-item {
    display: flex;
    flex-direction: column;
    gap: 4px;
    min-width: 0;
}

.info-label {
    font-size: 10px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    color: var(--text);
}

.info-item strong {
    font-size: 13px;
    color: var(--text-h);
}

.members-item {
    grid-column: 1 / -1;
}

.members-row {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
}

.member-chip {
    font-size: 11px;
    font-weight: 600;
    color: var(--accent);
    background: var(--accent-soft);
    padding: 4px 10px;
    border-radius: 999px;
}

/* PROGRESSION */

.progress-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-l);
    padding: 24px;
    margin-bottom: 22px;
}

.progress-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 14px;
}

.progress-top h2 {
    font-family: var(--display);
    font-size: 17px;
    color: var(--text-h);
    margin: 0;
}

.progress-pct {
    font-family: var(--display);
    font-size: 30px;
    font-weight: 700;
}

.progress-bar {
    height: 10px;
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.08);
    overflow: hidden;
}

.progress-fill {
    display: block;
    height: 100%;
    border-radius: 10px;
    transition: width 0.6s cubic-bezier(0.22, 1, 0.36, 1);
}

.progress-legend {
    margin-top: 10px;
    font-size: 12px;
    color: var(--text);
}

.mini-stats {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
    gap: 12px;
    margin-top: 18px;
}

.mini-stat {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 4px;
    padding: 14px 10px;
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-radius: 12px;
    color: var(--accent);
}

.mini-stat.done { color: var(--success); }
.mini-stat.running { color: var(--warning); }
.mini-stat.late { color: var(--danger); }

.mini-stat strong {
    font-family: var(--display);
    font-size: 20px;
    color: var(--text-h);
}

.mini-stat span {
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    color: var(--text);
}

/* ONGLETS */

.detail-tabs {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
    margin-bottom: 16px;
    border-bottom: 1px solid var(--border);
    padding-bottom: 12px;
}

.detail-tabs button {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--text);
    font-family: inherit;
    font-size: 13px;
    font-weight: 600;
    padding: 9px 16px;
    border-radius: 999px;
    cursor: pointer;
    transition: 0.2s;
}

.detail-tabs button.active {
    background: var(--accent-soft);
    border-color: var(--accent-border);
    color: var(--accent);
}

.tab-count {
    font-size: 10px;
    font-weight: 700;
    background: var(--surface-2);
    border-radius: 999px;
    padding: 2px 7px;
}

.detail-tabs button.active .tab-count {
    background: var(--accent);
    color: white;
}

.tab-toolbar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 16px;
}

.tab-hint {
    margin: 0;
    font-size: 12px;
    color: var(--text);
}

.mini-btn {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    border: none;
    border-radius: 10px;
    background: var(--accent);
    color: white;
    font-family: inherit;
    font-size: 12px;
    font-weight: 700;
    padding: 9px 16px;
    cursor: pointer;
    transition: 0.2s;
}

.mini-btn:hover:not(:disabled) {
    background: var(--accent-strong);
}

.mini-btn:disabled {
    opacity: 0.55;
    cursor: default;
}

/* FILTRES TÂCHES */

.status-filters {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
}

.status-filters button {
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--text);
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    padding: 8px 14px;
    border-radius: 999px;
    cursor: pointer;
    transition: 0.2s;
}

.status-filters button:hover {
    border-color: var(--accent-border);
    color: var(--text-h);
}

.status-filters button.active {
    background: var(--accent-soft);
    border-color: var(--accent-border);
    color: var(--accent);
}

/* TÂCHES */

.task-list {
    display: flex;
    flex-direction: column;
    gap: 8px;
}

.task-row {
    position: relative;
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 14px 16px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    cursor: pointer;
    font-family: inherit;
    color: var(--text-h);
    text-align: left;
    transition: border-color 0.2s, transform 0.2s;
    overflow: hidden;
}

.task-row:hover {
    border-color: var(--accent-border);
    transform: translateX(4px);
}

.status-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    flex-shrink: 0;
}

.task-name {
    font-size: 14px;
    font-weight: 600;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.task-meta {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 11px;
    color: var(--text);
    white-space: nowrap;
}

.task-priority {
    font-size: 10px;
    color: var(--text);
    text-transform: uppercase;
    letter-spacing: 0.4px;
    white-space: nowrap;
}

.status-chip {
    margin-left: auto;
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    padding: 4px 10px;
    border-radius: 999px;
    white-space: nowrap;
}

.task-progress {
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    height: 3px;
    background: rgba(255, 255, 255, 0.05);
}

.task-progress span {
    display: block;
    height: 100%;
    transition: width 0.4s ease;
}

/* DOCUMENTS */

.doc-list {
    display: flex;
    flex-direction: column;
    gap: 8px;
}

.doc-row {
    display: flex;
    align-items: center;
    gap: 14px;
    padding: 13px 16px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
}

.doc-icon {
    color: var(--accent);
    flex-shrink: 0;
}

.doc-info {
    flex: 1;
    min-width: 0;
}

.doc-info strong {
    display: block;
    font-size: 13px;
    color: var(--text-h);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.doc-info small {
    font-size: 11px;
    color: var(--text);
}

.doc-action {
    width: 34px;
    height: 34px;
    border: 1px solid var(--border);
    border-radius: 9px;
    background: var(--surface-2);
    color: var(--text);
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    transition: 0.2s;
}

.doc-action:hover {
    color: var(--accent);
    border-color: var(--accent-border);
}

.doc-action.danger:hover {
    color: var(--danger);
    border-color: rgba(239, 68, 68, 0.4);
}

/* COMMENTAIRES */

.comment-list {
    display: flex;
    flex-direction: column;
    gap: 12px;
    margin-bottom: 18px;
}

.comment-row {
    display: flex;
    gap: 12px;
    align-items: flex-start;
}

.comment-avatar {
    width: 34px;
    height: 34px;
    border-radius: 50%;
    background: var(--accent-soft);
    color: var(--accent);
    font-size: 13px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.comment-body {
    flex: 1;
    min-width: 0;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 12px 14px;
}

.comment-head {
    display: flex;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 4px;
}

.comment-head strong {
    font-size: 12px;
    color: var(--text-h);
}

.comment-head small {
    font-size: 11px;
    color: var(--text);
    white-space: nowrap;
}

.comment-body p {
    margin: 0;
    font-size: 13px;
    color: var(--text-h);
    white-space: pre-wrap;
    word-break: break-word;
}

.comment-input {
    display: flex;
    gap: 10px;
}

.comment-input input {
    flex: 1;
    padding: 12px 16px;
    border: 1px solid var(--border);
    border-radius: 12px;
    background: var(--surface);
    color: var(--text-h);
    font-family: inherit;
    font-size: 14px;
    outline: none;
}

.comment-input input:focus {
    border-color: var(--accent);
}

/* NOTES */

.notes-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 14px;
}

.note-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-l);
    padding: 18px;
}

.note-card h3 {
    display: flex;
    align-items: center;
    gap: 8px;
    font-family: var(--display);
    font-size: 14px;
    color: var(--text-h);
    margin: 0 0 10px;
}

.note-card h3 svg {
    color: var(--accent);
}

.note-card p {
    margin: 0;
    font-size: 13px;
    color: var(--text);
    white-space: pre-wrap;
}

/* MODALES */

.modal-overlay {
    position: fixed;
    inset: 0;
    z-index: 1200;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 20px;
    background: rgba(2, 6, 23, 0.72);
    backdrop-filter: blur(6px);
}

.project-modal {
    width: 100%;
    max-width: 520px;
    background: var(--surface);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-l);
    padding: 26px;
    max-height: 90dvh;
    overflow-y: auto;
}

.modal-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 20px;
}

.modal-head h2 {
    font-family: var(--display);
    font-size: 19px;
    color: var(--text-h);
    margin: 0;
}

.close-btn {
    width: 34px;
    height: 34px;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--surface-2);
    color: var(--text);
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    transition: 0.2s;
}

.field {
    display: flex;
    flex-direction: column;
    gap: 8px;
    margin-bottom: 14px;
}

.field > span {
    font-size: 11px;
    font-weight: 600;
    color: var(--text);
    text-transform: uppercase;
    letter-spacing: 0.5px;
    display: inline-flex;
    align-items: center;
    gap: 5px;
}

.field input,
.field textarea,
.field select {
    width: 100%;
    box-sizing: border-box;
    padding: 11px 13px;
    border-radius: 11px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text-h);
    font-family: inherit;
    font-size: 14px;
    outline: none;
    resize: vertical;
    transition: border-color 0.2s;
}

.field input:focus,
.field textarea:focus,
.field select:focus {
    border-color: var(--accent);
}

.field-2col {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
}

.check-field {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 14px;
    cursor: pointer;
    font-size: 13px;
    color: var(--text-h);
}

.check-field input {
    width: 16px;
    height: 16px;
    accent-color: var(--accent);
}

.member-select {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
}

.member-option {
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text);
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    padding: 7px 14px;
    border-radius: 999px;
    cursor: pointer;
    transition: 0.15s;
}

.member-option.selected {
    background: var(--accent-soft);
    border-color: var(--accent-border);
    color: var(--accent);
}

.form-error {
    color: var(--danger);
    font-size: 13px;
    margin: 0 0 14px;
}

.modal-actions {
    display: flex;
    gap: 10px;
    justify-content: flex-end;
    margin-top: 18px;
}

.btn-cancel,
.btn-create {
    border-radius: 11px;
    padding: 12px 20px;
    font-family: inherit;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
    transition: 0.2s;
}

.btn-cancel {
    border: 1px solid var(--border);
    background: transparent;
    color: var(--text);
}

.btn-cancel:hover {
    color: var(--text-h);
    border-color: var(--border-strong);
}

.btn-create {
    border: none;
    background: var(--accent);
    color: white;
}

.btn-create:hover:not(:disabled) {
    background: var(--accent-strong);
}

.btn-create:disabled {
    opacity: 0.6;
    cursor: default;
}

.empty {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-l);
    padding: 40px;
    text-align: center;
    color: var(--text);
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 8px;
}

/* RESPONSIVE */

@media (max-width: 640px) {
    .project-page {
        padding: 16px;
    }

    .project-title h1 {
        font-size: 21px;
    }

    .project-icon {
        width: 46px;
        height: 46px;
        font-size: 21px;
        border-radius: 12px;
    }

    .header-side {
        width: 100%;
    }

    .task-row {
        flex-wrap: wrap;
        gap: 8px;
    }

    .status-chip {
        margin-left: 0;
    }

    .field-2col {
        grid-template-columns: 1fr;
    }

    .comment-input {
        flex-direction: column;
    }

    .modal-overlay {
        padding: 0;
        align-items: flex-end;
    }

    .project-modal {
        max-width: none;
        border-radius: 20px 20px 0 0;
        padding-bottom: max(26px, env(safe-area-inset-bottom));
    }
}
</style>
