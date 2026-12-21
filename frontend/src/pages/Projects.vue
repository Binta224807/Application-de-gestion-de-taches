<script setup>
import { ref, computed, onMounted } from "vue";
import { useRouter } from "vue-router";
import api from "../services/api";
import { spaceName, isPersonal, isAdmin, spaceState } from "../services/space";
import {
    FolderKanban, Star, CircleCheck, Plus, X, Trash2,
    Search, LayoutGrid, Clock, Pause, Archive,
    TriangleAlert, Users,
} from "lucide-vue-next";

const router = useRouter();

const projects = ref([]);
const loading = ref(true);
const loadError = ref("");

// Création : libre en espace personnel, réservée
// aux admins en organisation
const canCreate = computed(
    () => isPersonal.value || isAdmin.value
);

const COLORS = [
    "#6366f1", "#3b82f6", "#06b6d4", "#22c55e",
    "#f59e0b", "#ef4444", "#ec4899", "#8b5cf6",
];

const ICONS = [
    "📁", "🚀", "💼", "🎯", "📊", "📈", "🗂️", "📋",
    "🏠", "🏢", "🏗️", "🛒", "💰", "💳", "🧾", "📦",
    "💡", "🔧", "⚙️", "🔬", "🧪", "🎨", "✏️", "📐",
    "📱", "💻", "🌐", "☁️", "🔒", "🤖", "📡", "🖥️",
    "📚", "🎓", "🏥", "⚖️", "🌱", "🍽️", "✈️", "🏆",
    "🎵", "🎬", "📷", "🎮", "⚽", "🏋️", "🧘", "🎁",
];

const STATUS = {
    draft: { label: "Brouillon", color: "#94a3b8" },
    preparation: { label: "En préparation", color: "#8b5cf6" },
    ready: { label: "À démarrer", color: "#06b6d4" },
    in_progress: { label: "En cours", color: "#3b82f6" },
    paused: { label: "En pause", color: "#f59e0b" },
    waiting: { label: "En attente", color: "#f97316" },
    done: { label: "Terminé", color: "#22c55e" },
    archived: { label: "Archivé", color: "#64748b" },
};

const statusLabel = (s) => STATUS[s]?.label || s;
const statusColor = (s) => STATUS[s]?.color || "var(--accent)";

const PRIORITY_LABELS = {
    low: "Faible", medium: "Moyenne",
    high: "Élevée", urgent: "Urgente",
};

// ---------- Création ----------

const showForm = ref(false);
const saving = ref(false);
const formError = ref("");

const form = ref({
    name: "",
    description: "",
    color: COLORS[0],
    icon: ICONS[0],
});

// ---------- Recherche / filtres ----------

const search = ref("");
const tab = ref("all");
const fDepartment = ref("");
const fLead = ref("");
const fYear = ref("");
const ordering = ref("-created");

const TABS = [
    { key: "all", label: "Tous" },
    { key: "active", label: "Actifs" },
    { key: "preparation", label: "En préparation" },
    { key: "suspended", label: "Suspendus" },
    { key: "done", label: "Terminés" },
    { key: "archived", label: "Archivés" },
    { key: "mine", label: "Mes projets" },
];

const meId = computed(() => spaceState.user?.id);

const tabFilter = (p) => {
    switch (tab.value) {
        case "active":
            return ["ready", "in_progress"].includes(p.status);
        case "preparation":
            return ["draft", "preparation"].includes(p.status);
        case "suspended":
            return ["paused", "waiting"].includes(p.status);
        case "done":
            return p.status === "done";
        case "archived":
            return p.status === "archived";
        case "mine":
            return (
                p.lead === meId.value
                || (p.members || []).some((m) => m.id === meId.value)
                || p.user === meId.value
            );
        default:
            return true;
    }
};

const departments = computed(() =>
    [...new Set(projects.value.map((p) => p.department).filter(Boolean))].sort()
);

const leads = computed(() => {
    const map = new Map();
    projects.value.forEach((p) => {
        if (p.lead && p.lead_username) {
            map.set(p.lead, p.lead_username);
        }
    });
    return [...map.entries()].map(([id, name]) => ({ id, name }));
});

const years = computed(() =>
    [...new Set(
        projects.value.map((p) => new Date(p.created_at).getFullYear())
    )].sort((a, b) => b - a)
);

const filtered = computed(() => {
    let list = projects.value.filter(tabFilter);

    const q = search.value.trim().toLowerCase();
    if (q) {
        list = list.filter((p) =>
            (p.name || "").toLowerCase().includes(q)
            || (p.description || "").toLowerCase().includes(q)
            || (p.objectives || "").toLowerCase().includes(q)
        );
    }

    if (fDepartment.value) {
        list = list.filter((p) => p.department === fDepartment.value);
    }
    if (fLead.value) {
        list = list.filter((p) => String(p.lead) === String(fLead.value));
    }
    if (fYear.value) {
        list = list.filter(
            (p) => new Date(p.created_at).getFullYear() === Number(fYear.value)
        );
    }

    const [field, dir] = ordering.value.startsWith("-")
        ? [ordering.value.slice(1), -1]
        : [ordering.value, 1];

    const key = { created: "created_at", deadline: "deadline" }[field] || field;

    return [...list].sort((a, b) => {
        const va = a[key] || "";
        const vb = b[key] || "";
        if (!va && !vb) return 0;
        if (!va) return 1;
        if (!vb) return -1;
        return va < vb ? -dir : va > vb ? dir : 0;
    });
});

// ---------- Stats ----------

const stat = (fn) => projects.value.filter(fn).length;

const stats = computed(() => ({
    total: projects.value.length,
    active: stat((p) => ["ready", "in_progress"].includes(p.status)),
    prep: stat((p) => ["draft", "preparation"].includes(p.status)),
    late: stat((p) => p.is_overdue),
    suspended: stat((p) => ["paused", "waiting"].includes(p.status)),
    done: stat((p) => p.status === "done"),
    archived: stat((p) => p.status === "archived"),
}));

const hasFilters = computed(() =>
    search.value || fDepartment.value || fLead.value || fYear.value
);

const resetFilters = () => {
    search.value = "";
    fDepartment.value = "";
    fLead.value = "";
    fYear.value = "";
};

// ---------- Actions ----------

const loadProjects = async () => {
    try {
        loading.value = true;
        loadError.value = "";
        const response = await api.get("projects/");
        projects.value = response.data;
    } catch (error) {
        console.error(error);
        loadError.value =
            error.response?.data?.detail ||
            error.response?.data?.error ||
            "Impossible de charger les projets.";
    } finally {
        loading.value = false;
    }
};

const openForm = () => {
    form.value = {
        name: "",
        description: "",
        color: COLORS[0],
        icon: ICONS[0],
    };
    formError.value = "";
    showForm.value = true;
};

const createProject = async () => {
    if (!form.value.name.trim()) {
        formError.value = "Le nom du projet est requis.";
        return;
    }

    try {
        saving.value = true;
        formError.value = "";

        const { data } = await api.post("projects/", {
            name: form.value.name.trim(),
            description: form.value.description.trim(),
            color: form.value.color,
            icon: form.value.icon,
        });

        showForm.value = false;
        router.push(`/projects/${data.id}`);
    } catch (error) {
        const data = error.response?.data;

        formError.value =
            data?.name?.[0] ||
            data?.detail ||
            data?.error ||
            "Erreur lors de la création.";
    } finally {
        saving.value = false;
    }
};

const goProject = (id) => router.push(`/projects/${id}`);

const deleteProject = async (project) => {
    const tasksInfo = project.total_tasks
        ? ` Ses ${project.total_tasks} tâche(s) seront conservées sans projet.`
        : "";

    if (!confirm(`Supprimer le projet « ${project.name} » ?${tasksInfo}`)) {
        return;
    }

    try {
        await api.delete(`projects/${project.id}/`);
        projects.value = projects.value.filter((p) => p.id !== project.id);
    } catch (error) {
        console.error("Erreur suppression projet :", error);
    }
};

const fmtDate = (d) =>
    d ? new Date(d).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" }) : null;

onMounted(loadProjects);
</script>

<template>
<div class="projects-page">

    <header class="page-header anim-fade-up">
        <div>
            <h1>
                <FolderKanban :size="26" class="page-icon" />
                Projets
            </h1>
            <p>Bibliothèque de {{ spaceName }}</p>
        </div>

        <button
            v-if="canCreate"
            class="new-project-btn"
            @click="openForm"
        >
            <Plus :size="16" /> Nouveau projet
        </button>
    </header>


    <div v-if="loading" class="loading">
        <div class="loading-dots"><span></span><span></span><span></span></div>
    </div>


    <template v-else-if="loadError">
        <div class="empty">
            <FolderKanban :size="44" />
            <h2>Impossible de charger les projets</h2>
            <p>{{ loadError }}</p>
        </div>
    </template>


    <template v-else>

        <!-- STATS -->
        <div v-if="projects.length" class="stats-row stagger">
            <div class="stat">
                <LayoutGrid :size="15" />
                <strong>{{ stats.total }}</strong>
                <span>Total</span>
            </div>
            <div class="stat active">
                <Clock :size="15" />
                <strong>{{ stats.active }}</strong>
                <span>Actifs</span>
            </div>
            <div class="stat prep">
                <FolderKanban :size="15" />
                <strong>{{ stats.prep }}</strong>
                <span>Préparation</span>
            </div>
            <div class="stat late">
                <TriangleAlert :size="15" />
                <strong>{{ stats.late }}</strong>
                <span>En retard</span>
            </div>
            <div class="stat susp">
                <Pause :size="15" />
                <strong>{{ stats.suspended }}</strong>
                <span>Suspendus</span>
            </div>
            <div class="stat done">
                <CircleCheck :size="15" />
                <strong>{{ stats.done }}</strong>
                <span>Terminés</span>
            </div>
            <div class="stat arch">
                <Archive :size="15" />
                <strong>{{ stats.archived }}</strong>
                <span>Archivés</span>
            </div>
        </div>


        <!-- ONGLETS + RECHERCHE -->
        <div v-if="projects.length" class="toolbar">

            <div class="tabs">
                <button
                    v-for="t in TABS"
                    :key="t.key"
                    :class="{ active: tab === t.key }"
                    @click="tab = t.key"
                >
                    {{ t.label }}
                </button>
            </div>

            <div class="search-box">
                <Search :size="14" />
                <input
                    v-model="search"
                    type="search"
                    placeholder="Rechercher un projet…"
                />
            </div>

        </div>


        <!-- FILTRES -->
        <div v-if="projects.length" class="filters">

            <select v-model="fDepartment">
                <option value="">Tous les départements</option>
                <option v-for="d in departments" :key="d" :value="d">
                    {{ d }}
                </option>
            </select>

            <select v-if="!isPersonal && leads.length" v-model="fLead">
                <option value="">Tous les responsables</option>
                <option v-for="l in leads" :key="l.id" :value="l.id">
                    {{ l.name }}
                </option>
            </select>

            <select v-model="fYear">
                <option value="">Toutes les années</option>
                <option v-for="y in years" :key="y" :value="y">{{ y }}</option>
            </select>

            <select v-model="ordering">
                <option value="-created">Plus récents</option>
                <option value="created">Plus anciens</option>
                <option value="name">Nom A→Z</option>
                <option value="-name">Nom Z→A</option>
                <option value="deadline">Échéance proche</option>
            </select>

            <button
                v-if="hasFilters"
                class="reset-filters"
                @click="resetFilters"
            >
                <X :size="13" /> Réinitialiser
            </button>

        </div>


        <!-- GRILLE -->
        <div v-if="filtered.length" class="projects-grid stagger">

            <button
                v-for="p in filtered"
                :key="p.id"
                class="project-card"
                @click="goProject(p.id)"
            >
                <div class="card-top">

                    <span
                        class="project-icon"
                        :style="{ background: (p.color || '#6366f1') + '22' }"
                    >
                        {{ p.icon || "📁" }}
                    </span>

                    <div class="project-names">
                        <strong>{{ p.name }}</strong>
                        <small>
                            {{ p.department || p.category || p.description || "—" }}
                        </small>
                    </div>

                    <Star
                        v-if="p.is_favorite"
                        :size="15"
                        class="fav-icon"
                    />

                    <button
                        v-if="p.can_manage"
                        class="delete-project"
                        title="Supprimer le projet"
                        @click.stop="deleteProject(p)"
                    >
                        <Trash2 :size="15" />
                    </button>

                </div>

                <div class="card-meta">
                    <span
                        class="status-badge"
                        :style="{
                            color: statusColor(p.status),
                            background: statusColor(p.status) + '1f',
                        }"
                    >
                        {{ statusLabel(p.status) }}
                    </span>

                    <span v-if="p.is_overdue" class="overdue-badge">
                        En retard
                    </span>

                    <span v-if="p.priority && p.priority !== 'medium'" class="meta-chip">
                        {{ PRIORITY_LABELS[p.priority] }}
                    </span>

                    <span v-if="p.lead_username" class="meta-chip">
                        <Users :size="11" /> {{ p.lead_username }}
                    </span>

                    <span v-if="p.deadline" class="meta-chip">
                        Échéance {{ fmtDate(p.deadline) }}
                    </span>
                </div>

                <div class="card-progress">

                    <div class="progress-info">
                        <span class="progress-count">
                            <CircleCheck :size="12" />
                            {{ p.completed_tasks }}/{{ p.total_tasks }} tâches
                        </span>
                        <span
                            class="progress-pct"
                            :style="{ color: p.color || 'var(--accent)' }"
                        >
                            {{ p.progress }}%
                        </span>
                    </div>

                    <div class="progress-bar">
                        <span
                            class="progress-fill"
                            :style="{
                                width: p.progress + '%',
                                background: p.color || 'var(--accent)',
                            }"
                        />
                    </div>

                </div>

            </button>

        </div>


        <div v-else-if="projects.length" class="empty">
            <Search :size="40" />
            <h2>Aucun projet ne correspond</h2>
            <p>Essaie d'autres critères ou réinitialise les filtres.</p>
            <button class="reset-filters big" @click="resetFilters">
                <X :size="14" /> Réinitialiser les filtres
            </button>
        </div>


        <div v-else class="empty">
            <FolderKanban :size="44" />
            <h2>Aucun projet</h2>
            <p v-if="canCreate">
                Crée un projet pour regrouper tes tâches et suivre leur avancement.
            </p>
            <p v-else>
                Aucun projet ne vous est associé pour le moment.
            </p>

            <button
                v-if="canCreate"
                class="new-project-btn"
                @click="openForm"
            >
                <Plus :size="16" /> Nouveau projet
            </button>
        </div>

    </template>


    <!-- MODALE CRÉATION -->
    <Transition name="modal">

        <div
            v-if="showForm"
            class="modal-overlay"
            @click.self="showForm = false"
        >

            <div class="project-modal anim-pop">

                <div class="modal-head">
                    <h2>Nouveau projet</h2>
                    <button class="close-btn" @click="showForm = false">
                        <X :size="17" />
                    </button>
                </div>

                <label class="field">
                    <span>Nom du projet *</span>
                    <input
                        v-model="form.name"
                        type="text"
                        placeholder="Ex : Refonte du site web"
                        maxlength="150"
                        @keyup.enter="createProject"
                    />
                </label>

                <label class="field">
                    <span>Description</span>
                    <textarea
                        v-model="form.description"
                        rows="3"
                        placeholder="Objectif du projet (optionnel)"
                    />
                </label>

                <div class="field">
                    <span>Couleur</span>
                    <div class="color-row">
                        <button
                            v-for="c in COLORS"
                            :key="c"
                            class="color-swatch"
                            :class="{ active: form.color === c }"
                            :style="{ background: c }"
                            @click="form.color = c"
                        />
                    </div>
                </div>

                <div class="field">
                    <span>Icône</span>
                    <div class="icon-row">
                        <button
                            v-for="i in ICONS"
                            :key="i"
                            class="icon-choice"
                            :class="{ active: form.icon === i }"
                            @click="form.icon = i"
                        >
                            {{ i }}
                        </button>
                    </div>
                </div>

                <p v-if="formError" class="form-error">{{ formError }}</p>

                <div class="modal-actions">
                    <button
                        class="btn-cancel"
                        @click="showForm = false"
                    >
                        Annuler
                    </button>
                    <button
                        class="btn-create"
                        :disabled="saving"
                        @click="createProject"
                    >
                        {{ saving ? "Création..." : "Créer le projet" }}
                    </button>
                </div>

            </div>

        </div>

    </Transition>

</div>
</template>

<style scoped>
.projects-page {
    min-height: 100vh;
    padding: 32px;
    background: transparent;
    color: var(--text);
}

.page-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 16px;
    flex-wrap: wrap;
    margin-bottom: 22px;
}

.page-header h1 {
    display: flex;
    align-items: center;
    gap: 10px;
    font-family: var(--display);
    font-size: 28px;
    color: var(--text-h);
    margin: 0;
}

.page-icon {
    color: var(--accent);
}

.page-header p {
    margin: 4px 0 0;
    font-size: 13px;
}

.loading {
    height: 300px;
    display: flex;
    align-items: center;
    justify-content: center;
}

/* STATS */

.stats-row {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
    gap: 10px;
    margin-bottom: 20px;
}

.stat {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 3px;
    padding: 14px 8px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    color: var(--accent);
}

.stat.active { color: #3b82f6; }
.stat.prep { color: #8b5cf6; }
.stat.late { color: var(--danger); }
.stat.susp { color: var(--warning); }
.stat.done { color: var(--success); }
.stat.arch { color: #64748b; }

.stat strong {
    font-family: var(--display);
    font-size: 21px;
    color: var(--text-h);
}

.stat span {
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    color: var(--text);
}

/* TOOLBAR */

.toolbar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 12px;
}

.tabs {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
}

.tabs button {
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

.tabs button:hover {
    border-color: var(--accent-border);
    color: var(--text-h);
}

.tabs button.active {
    background: var(--accent-soft);
    border-color: var(--accent-border);
    color: var(--accent);
}

.search-box {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 0 14px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 999px;
    color: var(--text);
    min-width: 220px;
    flex: 0 1 300px;
}

.search-box input {
    flex: 1;
    border: none;
    background: transparent;
    color: var(--text-h);
    font-family: inherit;
    font-size: 13px;
    padding: 10px 0;
    outline: none;
}

/* FILTRES */

.filters {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 20px;
}

.filters select {
    padding: 9px 12px;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--surface);
    color: var(--text-h);
    font-family: inherit;
    font-size: 12px;
    cursor: pointer;
    outline: none;
}

.filters select:focus {
    border-color: var(--accent);
}

.reset-filters {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    border: 1px solid var(--border);
    background: transparent;
    color: var(--text);
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    padding: 8px 14px;
    border-radius: 10px;
    cursor: pointer;
    transition: 0.2s;
}

.reset-filters:hover {
    color: var(--danger);
    border-color: rgba(239, 68, 68, 0.4);
}

.reset-filters.big {
    padding: 12px 20px;
    margin-top: 8px;
}

/* GRILLE */

.projects-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
    gap: 16px;
}

.project-card {
    display: flex;
    flex-direction: column;
    gap: 14px;
    padding: 20px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-l);
    cursor: pointer;
    font-family: inherit;
    text-align: left;
    transition: border-color 0.25s, transform 0.25s, box-shadow 0.25s;
}

.project-card:hover {
    border-color: var(--accent-border);
    transform: translateY(-3px);
    box-shadow: 0 12px 30px rgba(0, 0, 0, 0.25);
}

.card-top {
    display: flex;
    align-items: center;
    gap: 14px;
}

.project-icon {
    width: 48px;
    height: 48px;
    border-radius: 13px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 22px;
    flex-shrink: 0;
}

.project-names {
    flex: 1;
    min-width: 0;
}

.project-names strong {
    display: block;
    color: var(--text-h);
    font-size: 15px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.project-names small {
    color: var(--text);
    font-size: 12px;
    display: block;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.fav-icon {
    color: var(--warning);
    flex-shrink: 0;
}

.delete-project {
    width: 32px;
    height: 32px;
    border: none;
    border-radius: 9px;
    background: transparent;
    color: var(--text);
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    opacity: 0;
    transition: 0.2s;
}

.project-card:hover .delete-project {
    opacity: 1;
}

.delete-project:hover {
    background: rgba(239, 68, 68, 0.15);
    color: var(--danger);
}

/* META */

.card-meta {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
}

.status-badge {
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    padding: 4px 10px;
    border-radius: 999px;
    white-space: nowrap;
}

.overdue-badge {
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    padding: 4px 10px;
    border-radius: 999px;
    color: var(--danger);
    background: rgba(239, 68, 68, 0.12);
    white-space: nowrap;
}

.meta-chip {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 11px;
    color: var(--text);
    background: var(--surface-2);
    border: 1px solid var(--border);
    padding: 4px 10px;
    border-radius: 999px;
    white-space: nowrap;
}

/* PROGRESSION */

.progress-info {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 8px;
}

.progress-count {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 12px;
    color: var(--text);
}

.progress-pct {
    font-family: var(--display);
    font-size: 17px;
    font-weight: 700;
}

.progress-bar {
    height: 8px;
    border-radius: 8px;
    background: rgba(255, 255, 255, 0.08);
    overflow: hidden;
}

.progress-fill {
    display: block;
    height: 100%;
    border-radius: 8px;
    transition: width 0.5s ease;
}

/* VIDE */

.empty {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 8px;
    padding: 70px 30px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-l);
    color: var(--text);
    text-align: center;
}

.empty h2 {
    color: var(--text-h);
    margin: 8px 0 0;
}

.empty p {
    margin-bottom: 10px;
}

/* BOUTON NOUVEAU */

.new-project-btn {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    border: none;
    border-radius: 12px;
    padding: 12px 20px;
    font-family: inherit;
    font-size: 14px;
    font-weight: 700;
    color: white;
    background: var(--accent);
    cursor: pointer;
    transition: transform 0.2s, box-shadow 0.2s, background 0.2s;
}

.new-project-btn:hover {
    background: var(--accent-strong);
    transform: translateY(-2px);
    box-shadow: 0 8px 22px rgba(59, 130, 246, 0.32);
}

/* MODALE */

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
    max-width: 460px;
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

.close-btn:hover {
    color: var(--text-h);
    border-color: var(--border-strong);
}

/* CHAMPS */

.field {
    display: flex;
    flex-direction: column;
    gap: 8px;
    margin-bottom: 16px;
}

.field > span {
    font-size: 12px;
    font-weight: 600;
    color: var(--text);
    text-transform: uppercase;
    letter-spacing: 0.5px;
}

.field input,
.field textarea {
    width: 100%;
    box-sizing: border-box;
    padding: 12px 14px;
    border-radius: 11px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text-h);
    font-family: inherit;
    font-size: 16px;
    outline: none;
    resize: vertical;
    transition: border-color 0.2s;
}

.field input:focus,
.field textarea:focus {
    border-color: var(--accent);
}

.color-row {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
}

.color-swatch {
    width: 34px;
    height: 34px;
    border-radius: 10px;
    border: 2px solid transparent;
    cursor: pointer;
    transition: transform 0.15s, border-color 0.15s;
    padding: 0;
}

.color-swatch:hover {
    transform: scale(1.12);
}

.color-swatch.active {
    border-color: white;
    box-shadow: 0 0 0 3px var(--accent-soft);
}

.icon-row {
    display: grid;
    grid-template-columns: repeat(8, 1fr);
    gap: 6px;
    max-height: 132px;
    overflow-y: auto;
    padding: 2px;
}

.icon-choice {
    aspect-ratio: 1;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    font-size: 18px;
    cursor: pointer;
    transition: border-color 0.15s, transform 0.15s;
    padding: 0;
    display: flex;
    align-items: center;
    justify-content: center;
}

.icon-choice:hover {
    transform: scale(1.08);
    border-color: var(--accent-border);
}

.icon-choice.active {
    border-color: var(--accent);
    background: var(--accent-soft);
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
    margin-top: 22px;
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

/* RESPONSIVE */

@media (max-width: 640px) {
    .projects-page {
        padding: 16px;
    }

    .projects-grid {
        grid-template-columns: 1fr;
    }

    .toolbar {
        flex-direction: column;
        align-items: stretch;
    }

    .search-box {
        flex: none;
        min-width: 0;
    }

    .new-project-btn {
        width: 100%;
        justify-content: center;
        min-height: 46px;
    }

    .delete-project {
        opacity: 1;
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
