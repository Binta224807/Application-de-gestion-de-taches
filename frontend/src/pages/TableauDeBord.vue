<template>

<div class="dashboard">

    <!-- HEADER -->

    <div class="dashboard-header">

        <div>
            <h1 class="dashboard-title">
                {{ greeting }}
            </h1>
            <p class="dashboard-subtitle">
                {{ subtitle }}
            </p>
        </div>

        <button
            class="new-task-btn"
            @click="router.push('/tasks')"
        >
            <Plus :size="17" />
            Nouvelle tâche
        </button>

    </div>


    <!-- LOADING -->

    <div
        v-if="loading"
        class="loading-container"
    >
        <div class="loading-dots"><span></span><span></span><span></span></div>
        <p>Chargement des données...</p>
    </div>


    <!-- CONTENT -->

    <template v-else>

        <!-- STATS PRINCIPALES -->

        <div class="stats-grid stagger">

            <StatCard
                title="Total des tâches"
                :icon="ClipboardList"
                :value="dashboard.total_tasks"
            />

            <StatCard
                title="À faire"
                :icon="FileEdit"
                :value="dashboard.todo_tasks"
            />

            <StatCard
                title="En cours"
                :icon="Hourglass"
                :value="dashboard.in_progress_tasks"
            />

            <StatCard
                title="Terminées"
                :icon="CircleCheck"
                :value="dashboard.done_tasks"
            />

            <StatCard
                title="En retard"
                :icon="TriangleAlert"
                :value="dashboard.overdue_tasks"
            />

            <StatCard
                title="Progression moyenne"
                :icon="Target"
                :value="Math.round(dashboard.average_progress) + '%'"
            />

        </div>


        <!-- PROJETS -->

        <section
            v-if="projectStats.total > 0 || myProjects.length"
            class="dashboard-section anim-fade-up"
        >

            <div class="section-head">
                <h2><FolderKanban :size="19" class="section-icon" /> Projets</h2>
                <router-link to="/projects" class="section-link">
                    Tout voir
                </router-link>
            </div>

            <div class="project-stats">
                <span><strong>{{ projectStats.total }}</strong> projets</span>
                <span><strong>{{ projectStats.active }}</strong> actifs</span>
                <span><strong>{{ projectStats.preparation }}</strong> en préparation</span>
                <span
                    v-if="projectStats.overdue"
                    class="late"
                ><strong>{{ projectStats.overdue }}</strong> en retard</span>
            </div>

            <div v-if="myProjects.length" class="my-projects">
                <button
                    v-for="p in myProjects"
                    :key="p.id"
                    class="my-project-row"
                    @click="router.push(`/projects/${p.id}`)"
                >
                    <span
                        class="mp-icon"
                        :style="{ background: (p.color || '#6366f1') + '22' }"
                    >{{ p.icon || "📁" }}</span>
                    <span class="mp-name">{{ p.name }}</span>
                    <span class="mp-meta">
                        {{ p.completed_tasks }}/{{ p.total_tasks }} tâches
                    </span>
                    <div class="mp-bar">
                        <span
                            :style="{
                                width: p.progress + '%',
                                background: p.color || 'var(--accent)',
                            }"
                        />
                    </div>
                    <span class="mp-pct">{{ p.progress }}%</span>
                </button>
            </div>

        </section>


        <!-- TABLE PAR MEMBRE (ADMIN D'ORGANISATION) -->

        <section
            v-if="showMembers"
            class="dashboard-section anim-fade-up"
        >

            <h2><Users :size="19" class="section-icon" /> Vue par membre</h2>

            <div class="employees-table-wrapper">

                <table class="employees-table">

                    <thead>

                        <tr>
                            <th>Membre</th>
                            <th>À faire</th>
                            <th>En cours</th>
                            <th>Terminées</th>
                            <th>En retard</th>
                            <th>Total</th>
                        </tr>

                    </thead>

                    <tbody>

                        <tr
                            v-for="employee in employeesStats"
                            :key="employee.id"
                            class="employee-row"
                            @click="goToEmployeeTasks(employee.id)"
                        >

                            <td class="employee-name">
                                {{ employee.username }}
                            </td>

                            <td>{{ employee.todo }}</td>
                            <td>{{ employee.in_progress }}</td>
                            <td>{{ employee.done }}</td>
                            <td>{{ employee.overdue }}</td>
                            <td>{{ employee.total }}</td>

                        </tr>

                    </tbody>

                </table>

            </div>

        </section>


        <!-- TÂCHES RÉCENTES -->

        <div class="dashboard-columns">

            <div class="column stagger">

                <section class="dashboard-section">

                    <h2><Flame :size="19" class="section-icon" /> Tâches urgentes</h2>

                    <ActivityList :tasks="urgentTasks" />

                </section>


                <section class="dashboard-section">

                    <h2><TriangleAlert :size="19" class="section-icon" /> Tâches en retard</h2>

                    <ActivityList :tasks="overdueTasks" />

                </section>

            </div>


            <div class="column stagger">

                <section class="dashboard-section">

                    <h2><CalendarClock :size="19" class="section-icon" /> Prochaines échéances</h2>

                    <ActivityList :tasks="upcomingTasks" />

                </section>

            </div>

        </div>

    </template>


</div>

</template>


<script setup>

import { ref, computed, onMounted } from "vue";
import { useRouter } from "vue-router";
import api from "../services/api";

import StatCard from "../components/StatCard.vue";
import ActivityList from "../components/ActivityList.vue";

import {
    ClipboardList,
    FileEdit,
    Hourglass,
    CircleCheck,
    TriangleAlert,
    Target,
    Users,
    Flame,
    CalendarClock,
    Plus,
    FolderKanban,
} from "lucide-vue-next";

const router = useRouter();

const loading = ref(true);

const dashboard = ref({
    total_tasks: 0,
    todo_tasks: 0,
    in_progress_tasks: 0,
    review_tasks: 0,
    done_tasks: 0,
    overdue_tasks: 0,
    archived_tasks: 0,
    average_progress: 0,
});

const employeesStats = ref([]);
const urgentTasks = ref([]);
const overdueTasks = ref([]);
const upcomingTasks = ref([]);
const projectStats = ref({
    total: 0,
    active: 0,
    preparation: 0,
    overdue: 0,
});
const myProjects = ref([]);

import {
    isAdmin,
    spaceName,
    isPersonal,
    spaceState,
} from "../services/space";

const isCEO = isAdmin;
const companyName = spaceName;

// Adaptation au type d'utilisateur connecté
const displayName = computed(
    () =>
        spaceState.user?.first_name ||
        spaceState.user?.username ||
        ""
);

const greeting = computed(() =>
    displayName.value
        ? `Bonjour, ${displayName.value}`
        : "Tableau de bord"
);

const subtitle = computed(() => {
    if (isPersonal.value) {
        return "Espace personnel";
    }
    if (isAdmin.value) {
        return `Pilotage de ${companyName.value}`;
    }
    const title = spaceState.user?.title;
    return title
        ? `${title} — ${companyName.value}`
        : `Vos tâches — ${companyName.value}`;
});

// Table des membres : seulement pour un admin DANS une organisation
const showMembers = computed(
    () => isAdmin.value && !isPersonal.value
);


const loadDashboard = async () => {

    try {

        const response = await api.get("dashboard/");

        const data = response.data;

        dashboard.value = {
            ...dashboard.value,
            ...data.stats,
        };

        employeesStats.value = data.employees_stats || [];

        upcomingTasks.value = data.upcoming_tasks || [];

        projectStats.value = data.project_stats || projectStats.value;

        myProjects.value = data.my_projects || [];

    }

    catch (error) {

        console.error("Erreur Dashboard :", error.response?.data || error);

    }

};


const loadUrgentTasks = async () => {

    try {

        const response = await api.get("tasks/?priority=urgent");

        urgentTasks.value = response.data;

    }

    catch (error) {

        console.error(error);

    }

};


const loadOverdueTasks = async () => {

    try {

        const response = await api.get("tasks/?overdue=true");

        overdueTasks.value = response.data;

    }

    catch (error) {

        console.error(error);

    }

};


const loadDashboardData = async () => {

    loading.value = true;

    await Promise.all([
        loadDashboard(),
        loadUrgentTasks(),
        loadOverdueTasks(),
    ]);

    loading.value = false;

};


const goToEmployeeTasks = (employeeId) => {

    router.push(`/tasks?assigned=${employeeId}`);

};


onMounted(() => {

    loadDashboardData();

});


</script>


<style scoped>

.dashboard {

    padding: 32px;
    min-height: 100vh;
    background: transparent;
    display: flex;
    flex-direction: column;
    gap: 32px;

}


.dashboard-header {

    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 16px;
    flex-wrap: wrap;

}


.dashboard-title {

    color: var(--text-h);
    font-size: 32px;
    font-weight: 800;
    font-family: var(--display);

}


.dashboard-subtitle {

    color: var(--text);
    margin-top: 8px;

}


.new-task-btn {

    display: inline-flex;
    align-items: center;
    gap: 8px;
    border: none;
    border-radius: 13px;
    padding: 13px 22px;
    font-family: inherit;
    font-size: 14px;
    font-weight: 700;
    color: white;
    background: var(--accent);
    cursor: pointer;
    transition: transform .2s, box-shadow .2s, background .2s;
    box-shadow: 0 6px 20px rgba(59, 130, 246, 0.28);

}


.new-task-btn:hover {

    background: var(--accent-strong);
    transform: translateY(-2px);
    box-shadow: 0 10px 28px rgba(59, 130, 246, 0.4);

}


.stats-grid {

    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 20px;

}


.dashboard-section {

    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 20px;
    padding: 24px;

}


.dashboard-section h2 {

    color: var(--text-h);
    margin-bottom: 20px;
    font-size: 20px;

}


/* SECTION PROJETS */

.section-head {

    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;

}

.section-head h2 {

    margin-bottom: 0;
    display: flex;
    align-items: center;
    gap: 8px;

}

.section-link {

    font-size: 13px;
    font-weight: 600;
    color: var(--accent);
    text-decoration: none;

}

.section-link:hover {

    text-decoration: underline;

}

.project-stats {

    display: flex;
    gap: 16px;
    flex-wrap: wrap;
    margin: 16px 0;
    font-size: 13px;
    color: var(--text);

}

.project-stats strong {

    color: var(--text-h);
    font-family: var(--display);
    font-size: 16px;

}

.project-stats .late strong {

    color: var(--danger);

}

.my-projects {

    display: flex;
    flex-direction: column;
    gap: 8px;

}

.my-project-row {

    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px 12px;
    border: 1px solid var(--border);
    border-radius: 12px;
    background: var(--surface-2);
    font-family: inherit;
    color: var(--text-h);
    cursor: pointer;
    text-align: left;
    transition: border-color 0.2s;

}

.my-project-row:hover {

    border-color: var(--accent-border);

}

.mp-icon {

    width: 34px;
    height: 34px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 16px;
    flex-shrink: 0;

}

.mp-name {

    font-size: 13px;
    font-weight: 600;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;

}

.mp-meta {

    font-size: 11px;
    color: var(--text);
    white-space: nowrap;
    margin-left: auto;

}

.mp-bar {

    width: 80px;
    height: 6px;
    border-radius: 6px;
    background: rgba(255, 255, 255, 0.08);
    overflow: hidden;
    flex-shrink: 0;

}

.mp-bar span {

    display: block;
    height: 100%;
    border-radius: 6px;

}

.mp-pct {

    font-size: 12px;
    font-weight: 700;
    color: var(--text-h);
    width: 38px;
    text-align: right;
    flex-shrink: 0;

}


.employees-table-wrapper {

    overflow-x: auto;

}


.employees-table {

    width: 100%;
    border-collapse: collapse;
    min-width: 500px;

}


.employees-table th,
.employees-table td {

    padding: 14px 16px;
    text-align: left;
    border-bottom: 1px solid var(--border);

}


.employees-table th {

    color: var(--text);
    font-size: 13px;
    text-transform: uppercase;
    letter-spacing: 0.5px;

}


.employees-table td {

    color: var(--text-strong);
    font-size: 15px;

}


.employee-row {

    cursor: pointer;
    transition: .2s;

}


.employee-row:hover {

    background: var(--accent-soft);

}


.employee-name {

    color: var(--text-h);
    font-weight: 600;

}


.dashboard-columns {

    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 24px;

}


.column {

    display: flex;
    flex-direction: column;
    gap: 24px;

}


.loading-container {

    color: var(--text);
    text-align: center;
    padding: 50px;

    display: flex;

    flex-direction: column;

    align-items: center;

    gap: 16px;

}


@media (max-width: 1024px) {

    .dashboard-columns {

        grid-template-columns: 1fr;

    }

}


@media (max-width: 768px) {

    .dashboard {

        padding: 18px 14px;
        gap: 20px;

    }

    .dashboard-title {

        font-size: 26px;

    }

    .stats-grid {

        grid-template-columns: 1fr 1fr;
        gap: 12px;

    }

    .dashboard-section {

        padding: 16px;

    }

    .employees-table th,
    .employees-table td {

        padding: 10px 12px;
        font-size: 13px;

    }

    .mp-meta,
    .mp-bar {

        display: none;

    }

}


@media (max-width: 480px) {

    .stats-grid {

        grid-template-columns: 1fr;

    }

}

</style>
