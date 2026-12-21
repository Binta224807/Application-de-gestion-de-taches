<script setup>

import { ref, reactive, onMounted, computed } from "vue";
import api from "../services/api";
import { formatDuration } from "../services/formatDuration.js";
import {
    FileText,
    FolderKanban,
    Users,
    Flag,
    CalendarDays,
    Settings2,
    Check,
    X,
    Mic,
} from "lucide-vue-next";


// ======================================================
// PROPS
// ======================================================

const props = defineProps({

    task: {

        type: Object,

        default: null,

    },

    defaultProject: {

        type: [Number, String],

        default: null,

    },

});


// ======================================================
// EMITS
// ======================================================

const emit = defineEmits([

    "close",

    "saved",

]);


// ======================================================
// ETAT
// ======================================================

const loading = ref(false);

const projects = ref([]);

const categories = ref([]);

const employees = ref([]);

import { isAdmin, isPersonal, spaceState } from "../services/space";
const canAssign = computed(() => isAdmin.value && !isPersonal.value);
const canCreateProject = computed(
    () => isPersonal.value || isAdmin.value
);



// ======================================================
// FORMULAIRE
// ======================================================

const form = reactive({

    title: props.task?.title || "",

    description: props.task?.description || "",

    project: props.task?.project?.id
        || props.defaultProject
        || "",

    category: props.task?.category?.id || "",

    assigned_to_ids: (props.task?.assigned_to || [])
        .map((u) => u.id),

    priority: props.task?.priority || "medium",

    status: props.task?.status || "todo",

    due_date: props.task?.due_date || "",

    due_time: props.task?.due_time || "",

    estimated_duration:
        props.task?.estimated_duration || 30,

    color:
        props.task?.color || "#3B82F6",

    is_favorite:
        props.task?.is_favorite || false,

});



// ======================================================
// ASSIGNATION MULTIPLE
// ======================================================

const toggleAssignee = (employeeId) => {

    const index =
        form.assigned_to_ids.indexOf(employeeId);

    if (index === -1) {

        form.assigned_to_ids.push(employeeId);

    }

    else {

        form.assigned_to_ids.splice(index, 1);

    }

};


// ======================================================
// CREATION PROJET
// ======================================================

const creatingProject = ref(false);

const newProject = reactive({

    name: "",

    description: "",

    color: "#6366F1",

    icon: "📁",

});



// ======================================================
// CREATION CATEGORIE
// ======================================================

const creatingCategory = ref(false);

const newCategory = reactive({

    name: "",

    color: "#8B5CF6",

    icon: "🏷️",

});



// ======================================================
// DICTEE VOCALE PAR CHAMP
// ======================================================

import { useSpeechRecognition } from "../services/speech";

const speech = useSpeechRecognition();
const dictationTarget = ref(null); // champ en cours d'écoute
const dictationFeedback = ref(""); // confirmation de sélection vocale

const _norm = (value) =>
    String(value || "")
        .toLowerCase()
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "");

// Retire les mots de liaison pour comparer le nom dicté
// à celui des projets / catégories / employés.
const _STOPWORDS = new Set([
    "le", "la", "les", "un", "une", "des", "de", "du", "d",
    "projet", "categorie", "catégorie", "dans", "pour", "avec",
    "assigne", "assignee", "a", "au", "aux", "lequel", "nom",
]);

const _cleanSpoken = (text) =>
    _norm(text)
        .split(/[^a-z0-9]+/)
        .filter((w) => w && !_STOPWORDS.has(w))
        .join(" ");

const _appendText = (field, text) => {
    const current = form[field] || "";
    form[field] = current ? `${current.trimEnd()} ${text}` : text;
};

const _scoreMatch = (candidate, spokenRaw) => {
    const spoken = _cleanSpoken(spokenRaw) || _norm(spokenRaw);
    const name = _norm(candidate);
    if (!spoken || !name) return 0;

    if (name === spoken) return 100;
    if (name.includes(spoken) || spoken.includes(name)) return 80;

    // Score par recouvrement de mots
    const spokenWords = new Set(spoken.split(" "));
    const nameWords = name.split(" ").filter(Boolean);
    const hits = nameWords.filter((w) => spokenWords.has(w)).length;
    if (hits) return hits * 10 + (hits === nameWords.length ? 15 : 0);

    return 0;
};

const _matchByName = (items, spoken, getName = (i) => i.name) => {
    let best = null;
    let bestScore = 0;

    for (const item of items) {
        const score = _scoreMatch(getName(item), spoken);
        if (score > bestScore) {
            bestScore = score;
            best = item;
        }
    }

    return bestScore >= 10 ? best : null;
};

const _parseDueDate = (text) => {
    const lower = _norm(text);
    const today = new Date();
    const iso = (d) => d.toISOString().slice(0, 10);

    if (/aujourd hui|today/.test(lower)) return iso(today);
    if (/demain|tomorrow/.test(lower)) {
        today.setDate(today.getDate() + 1);
        return iso(today);
    }

    const days = {
        lundi: 1, mardi: 2, mercredi: 3, jeudi: 4,
        vendredi: 5, samedi: 6, dimanche: 0,
    };
    for (const [name, target] of Object.entries(days)) {
        if (lower.includes(name)) {
            const diff = (target - today.getDay() + 7) % 7 || 7;
            today.setDate(today.getDate() + diff);
            return iso(today);
        }
    }

    const inDays = lower.match(/dans\s+(\d+)\s+jours?/);
    if (inDays) {
        today.setDate(today.getDate() + Number(inDays[1]));
        return iso(today);
    }

    const isoDate = text.match(/\d{4}-\d{2}-\d{2}/);
    if (isoDate) return isoDate[0];

    // Date française dictée : « le 15 mars 2027 », « 15/03/2027 »
    const frDate = _norm(text).match(
        /(?:le\s+)?(\d{1,2})\s+(janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre)(?:\s+(\d{4}))?/);
    if (frDate) {
        const months = {
            janvier: 0, fevrier: 1, mars: 2, avril: 3, mai: 4, juin: 5,
            juillet: 6, aout: 7, septembre: 8, octobre: 9, novembre: 10, decembre: 11,
        };
        const year = Number(frDate[3]) || today.getFullYear();
        return `${year}-${String(months[frDate[2]] + 1).padStart(2, "0")}-${frDate[1].padStart(2, "0")}`;
    }

    const slashDate = text.match(/(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{4})/);
    if (slashDate) {
        return `${slashDate[3]}-${slashDate[2].padStart(2, "0")}-${slashDate[1].padStart(2, "0")}`;
    }

    return null;
};

// « 14h30 », « quatorze heures trente », « à 15h », « midi », « minuit »
const _parseDueTime = (text) => {
    const lower = _norm(text).replace(/[-_]/g, " ");

    if (/\bmidi\b/.test(lower)) return "12:00";
    if (/\bminuit\b/.test(lower)) return "00:00";

    const digits = lower.match(/(\d{1,2})\s*(?:h|:|heures?)\s*(\d{2})?/);
    if (digits) {
        const h = Number(digits[1]);
        const m = digits[2] ? Number(digits[2]) : 0;
        if (h >= 0 && h <= 23 && m >= 0 && m <= 59) {
            return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
        }
    }

    // Heures en toutes lettres : « quatorze heures trente », « neuf heures »
    const hourWords = {
        zero: 0, une: 1, deux: 2, trois: 3, quatre: 4, cinq: 5,
        six: 6, sept: 7, huit: 8, neuf: 9, dix: 10, onze: 11,
        douze: 12, treize: 13, quatorze: 14, quinze: 15,
        seize: 16, "dix sept": 17, "dix-huit": 18, "dix huit": 18,
        "dix-neuf": 19, "dix neuf": 19, vingt: 20,
        "vingt et une": 21, "vingt et un": 21,
        "vingt-deux": 22, "vingt deux": 22,
        "vingt-trois": 23, "vingt trois": 23,
    };
    const minuteWords = {
        cinq: 5, dix: 10, quinze: 15, vingt: 20, "vingt-cinq": 25, "vingt cinq": 25,
        trente: 30, "trente-cinq": 35, "trente cinq": 35,
        quarante: 40, "quarante-cinq": 45, "quarante cinq": 45,
        cinquante: 50, "cinquante-cinq": 55, "cinquante cinq": 55,
    };

    const hourWord = Object.keys(hourWords)
        .sort((a, b) => b.length - a.length)
        .find((w) => lower.includes(w));

    if (hourWord && /heure/.test(lower)) {
        const h = hourWords[hourWord];
        let m = 0;
        const rest = lower.split(hourWord).join(" ");
        const minWord = Object.keys(minuteWords)
            .sort((a, b) => b.length - a.length)
            .find((w) => rest.includes(w));
        if (minWord) m = minuteWords[minWord];
        if (h <= 23) return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
    }

    return null;
};

const applyDictation = (field, text) => {
    switch (field) {
        case "title":
        case "description":
            _appendText(field, text);
            break;

        case "newProjectName":
            newProject.name = newProject.name
                ? `${newProject.name.trimEnd()} ${text}`
                : text;
            break;

        case "newCategoryName":
            newCategory.name = newCategory.name
                ? `${newCategory.name.trimEnd()} ${text}`
                : text;
            break;

        case "priority": {
            const lower = _norm(text);
            const labels = { urgent: "Urgente", high: "Élevée", medium: "Moyenne", low: "Faible" };
            let matched = null;
            if (/urgent/.test(lower)) matched = "urgent";
            else if (/elevee|haute|important/.test(lower)) matched = "high";
            else if (/moyenne|moyen|normal/.test(lower)) matched = "medium";
            else if (/faible|basse|mineure/.test(lower)) matched = "low";
            if (matched) {
                form.priority = matched;
                dictationFeedback.value = `Priorité : ${labels[matched]}`;
            }
            break;
        }

        case "due_date": {
            const date = _parseDueDate(text);
            if (date) {
                form.due_date = date;
                dictationFeedback.value = `Échéance : ${date}`;
            }
            break;
        }

        case "due_time": {
            const time = _parseDueTime(text);
            if (time) {
                form.due_time = time;
                dictationFeedback.value = `Heure : ${time}`;
            }
            break;
        }

        case "project": {
            const found = _matchByName(projects.value, text);
            if (found) {
                form.project = found.id;
                dictationFeedback.value = `Projet : ${found.name}`;
            }
            break;
        }

        case "category": {
            const found = _matchByName(categories.value, text);
            if (found) {
                form.category = found.id;
                dictationFeedback.value = `Catégorie : ${found.name}`;
            }
            break;
        }

        case "assignee": {
            const found = _matchByName(employees.value, text, (e) => e.username);
            if (found) {
                toggleAssignee(found.id);
                const selected = form.assigned_to_ids.includes(found.id);
                dictationFeedback.value = selected
                    ? `Assigné : ${found.username}`
                    : `Retiré : ${found.username}`;
            }
            break;
        }
    }
};

const toggleDictation = (field) => {
    if (dictationTarget.value === field && speech.state.value === "listening") {
        speech.stop();
        return;
    }

    dictationTarget.value = field;
    dictationFeedback.value = "";

    speech.start({
        onFinal: (text) => applyDictation(field, text),
        onEnd: () => {
            dictationTarget.value = null;
        },
    });
};

const dictationActive = (field) =>
    dictationTarget.value === field && speech.state.value === "listening";

const dictationHint = computed(() => {
    if (speech.state.value === "listening" && dictationTarget.value) {
        return `Écoute : ${dictationTarget.value} — ${speech.interim.value || "parlez…"}`;
    }
    if (speech.state.value === "denied" || speech.state.value === "error") {
        return speech.message;
    }
    if (dictationFeedback.value) {
        return dictationFeedback.value;
    }
    return "";
});

// ======================================================
// ERREURS
// ======================================================

const errors = reactive({

    title: "",

    save: "",

});


// Nom du projet pré-sélectionné (depuis la fiche projet)

const lockedProjectName = computed(() => {

    if (!props.defaultProject) return null;

    return (
        projects.value.find(
            (p) => p.id === props.defaultProject
        )?.name || "ce projet"
    );

});



// ======================================================
// VALIDATION
// ======================================================

const validateForm = () => {


    errors.title = "";


    if (!form.title.trim()) {


        errors.title =
            "Le titre est obligatoire.";


        return false;


    }


    return true;


};



// ======================================================
// CHARGER PROJETS
// ======================================================

const loadProjects = async () => {


    try {


        const response = await api.get(
            "projects/"
        );


        projects.value = response.data;


    }


    catch(error){


        console.error(
            "Erreur projets :",
            error
        );


    }


};



// ======================================================
// CHARGER CATEGORIES
// ======================================================

const loadCategories = async () => {


    try {


        const response = await api.get(
            "categories/"
        );


        categories.value = response.data;


    }


    catch(error){


        console.error(
            "Erreur catégories :",
            error
        );


    }


};



// ======================================================
// CREER PROJET
// ======================================================

const createProject = async () => {


    const response = await api.post(

        "projects/",

        {

            name:newProject.name,

            description:newProject.description,

            color:newProject.color,

            icon:newProject.icon,

        }

    );


    await loadProjects();


    form.project = response.data.id;


    creatingProject.value = false;


    newProject.name = "";

};



// ======================================================
// CREER CATEGORIE
// ======================================================

const createCategory = async () => {


    const response = await api.post(

        "categories/",

        {


            name:newCategory.name,

            color:newCategory.color,

            icon:newCategory.icon,


        }

    );


    await loadCategories();


    form.category = response.data.id;


    creatingCategory.value = false;


    newCategory.name = "";


};



// ======================================================
// SAUVEGARDE TACHE
// ======================================================

const saveTask = async () => {


    errors.save = "";

    if(!validateForm())

        return;



    loading.value = true;



    try {



        let projectId = form.project;

        let categoryId = form.category;



        if(projectId === "__new__"){


            await createProject();


            projectId = form.project;


        }



        if(categoryId === "__new__"){


            await createCategory();


            categoryId = form.category;


        }

        // En organisation, un non-admin ne voit que les tâches
        // qui lui sont assignées : on s'auto-assigne pour que la
        // tâche créée reste visible dans le projet.

        let assignees = form.assigned_to_ids;

        if (
            !isPersonal.value
            && !canAssign.value
            && !assignees.length
            && spaceState.user?.id
        ) {

            assignees = [spaceState.user.id];

        }


        const taskData = {

            title: form.title,

            description: form.description,

            project_id: projectId || null,

            category_id: categoryId || null,

            assigned_to_ids: assignees,

            priority: form.priority,

            status: form.status,

            due_date: form.due_date || null,

            due_time: form.due_time || null,

            estimated_duration: Number(form.estimated_duration),

            color: form.color,

            is_favorite: form.is_favorite,

};



        if(props.task){


            await api.patch(

                `tasks/${props.task.id}/`,

                taskData

            );


        }

        else{


            await api.post(

                "tasks/",

                taskData

            );


        }



        emit("saved");


        emit("close");



    }


    catch(error){


        console.error(

            error.response?.data || error

        );


        const data = error.response?.data;

        let msg = "Erreur lors de l'enregistrement.";

        if (data && typeof data === "object") {

            const first =
                data.detail
                || data.error
                || Object.values(data)[0];

            msg = Array.isArray(first)
                ? String(first[0])
                : String(first);

        }

        errors.save = msg;


    }


    finally{


        loading.value = false;


    }



};



// ======================================================
// DUREE
// ======================================================

const increaseDuration = () => {


    form.estimated_duration += 5;


};



const decreaseDuration = () => {


    if(form.estimated_duration > 5){


        form.estimated_duration -= 5;


    }


};



// ======================================================
// FERMER
// ======================================================

const closeForm = () => {


    emit("close");


};



// ======================================================
// INIT
// ======================================================

const loadEmployees = async () => {

    if (!canAssign.value) return;

    try {

        const response = await api.get("employees/");

        employees.value = response.data;

    }

    catch (error) {

        console.error("Erreur employés :", error);

    }

};


onMounted(async()=>{


    await Promise.all([

        loadProjects(),

        loadCategories(),

        loadEmployees(),

    ]);


});


</script>

<template>

<div class="overlay">

    <div class="task-modal">


        <!-- HEADER -->

        <div class="modal-header">


            <div>

                <h2>

                    {{ props.task ? "Modifier la tâche" : "Nouvelle tâche" }}

                </h2>


                <p>

                    Organisez votre travail efficacement.

                </p>


            </div>



            <button

                class="close-btn"

                @click="closeForm"

            >

                <X :size="18" />

            </button>


        </div>



        <!-- INFORMATIONS -->

        <div class="section">


            <h3>
                <FileText :size="18" class="section-icon" /> Informations
            </h3>



            <p
                v-if="dictationHint"
                class="dictation-hint"
                :class="speech.state.value"
            >
                <Mic :size="13" />
                {{ dictationHint }}
            </p>

            <p v-if="!speech.supported" class="dictation-hint error">
                Ce navigateur ne prend pas en charge la dictée vocale. La saisie manuelle reste disponible.
            </p>


            <div class="label-row">
                <label>Titre *</label>
                <button
                    type="button"
                    class="field-mic"
                    :class="{ active: dictationActive('title') }"
                    :disabled="!speech.supported"
                    title="Dicter le titre"
                    @click="toggleDictation('title')"
                >
                    <Mic :size="13" />
                </button>
            </div>


            <input

                v-model="form.title"

                placeholder="Nom de la tâche"

            />



            <small

                v-if="errors.title"

                class="error"

            >

                {{ errors.title }}

            </small>




            <div class="label-row">
                <label>Description</label>
                <button
                    type="button"
                    class="field-mic"
                    :class="{ active: dictationActive('description') }"
                    :disabled="!speech.supported"
                    title="Dicter la description"
                    @click="toggleDictation('description')"
                >
                    <Mic :size="13" />
                </button>
            </div>


            <textarea

                v-model="form.description"

                placeholder="Décrivez votre tâche..."

            />



        </div>





        <!-- ORGANISATION -->

        <div class="section">


            <h3>
                <FolderKanban :size="18" class="section-icon" /> Organisation
            </h3>



            <div class="grid">


                <!-- PROJET -->


                <div>

                    <div class="label-row">
                        <label>Projet</label>
                        <button
                            v-if="!defaultProject"
                            type="button"
                            class="field-mic"
                            :class="{ active: dictationActive('project') }"
                            :disabled="!speech.supported"
                            title="Dicter le nom du projet"
                            @click="toggleDictation('project')"
                        >
                            <Mic :size="13" />
                        </button>
                    </div>



                    <div
                        v-if="defaultProject"
                        class="locked-project"
                    >
                        <FolderKanban :size="14" />
                        {{ lockedProjectName }}
                        <span class="locked-tag">lié</span>
                    </div>



                    <select

                        v-else
                        v-model="form.project"

                    >


                        <option value="">

                            Sans projet

                        </option>



                        <option

                            v-for="project in projects"

                            :key="project.id"

                            :value="project.id"

                        >

                            {{ project.name }}

                        </option>



                        <option
                            v-if="canCreateProject"
                            value="__new__"
                        >

                            + Créer un projet

                        </option>



                    </select>



                </div>





                <!-- CATEGORIE -->

                <div>

                    <div class="label-row">
                        <label>Catégorie</label>
                        <button
                            type="button"
                            class="field-mic"
                            :class="{ active: dictationActive('category') }"
                            :disabled="!speech.supported"
                            title="Dicter le nom de la catégorie"
                            @click="toggleDictation('category')"
                        >
                            <Mic :size="13" />
                        </button>
                    </div>



                    <select

                        v-model="form.category"

                    >


                        <option value="">

                            Sans catégorie

                        </option>



                        <option

                            v-for="category in categories"

                            :key="category.id"

                            :value="category.id"

                        >

                            {{ category.name }}

                        </option>




                        <option value="__new__">

                            + Créer une catégorie

                        </option>


                    </select>


                </div>



            </div>





            <!-- NOUVEAU PROJET -->


            <div

                v-if="form.project==='__new__'"

                class="create-box"

            >


                <h4>
                    Nouveau projet
                </h4>


                <div class="label-row">
                    <input

                        v-model="newProject.name"

                        placeholder="Nom du projet"

                    />
                    <button
                        type="button"
                        class="field-mic"
                        :class="{ active: dictationActive('newProjectName') }"
                        :disabled="!speech.supported"
                        title="Dicter le nom du projet"
                        @click="toggleDictation('newProjectName')"
                    >
                        <Mic :size="13" />
                    </button>
                </div>



                <textarea

                    v-model="newProject.description"

                    placeholder="Description du projet"

                />



                <button

                    class="create-btn"

                    @click="createProject"

                >

                    Créer le projet

                </button>



            </div>







            <!-- NOUVELLE CATEGORIE -->


            <div

                v-if="form.category==='__new__'"

                class="create-box"

            >


                <h4>
                    Nouvelle catégorie
                </h4>



                <div class="label-row">
                    <input

                        v-model="newCategory.name"

                        placeholder="Nom de la catégorie"

                    />
                    <button
                        type="button"
                        class="field-mic"
                        :class="{ active: dictationActive('newCategoryName') }"
                        :disabled="!speech.supported"
                        title="Dicter le nom de la catégorie"
                        @click="toggleDictation('newCategoryName')"
                    >
                        <Mic :size="13" />
                    </button>
                </div>



                <button

                    class="create-btn"

                    @click="createCategory"

                >

                    Créer la catégorie

                </button>



            </div>




        </div>







        <!-- ASSIGNATION -->

        <div
            v-if="canAssign"
            class="section"
        >

            <h3>
                <Users :size="18" class="section-icon" /> Assignation
            </h3>

            <div class="label-row">
                <label>Employés assignés</label>
                <button
                    type="button"
                    class="field-mic"
                    :class="{ active: dictationActive('assignee') }"
                    :disabled="!speech.supported || !employees.length"
                    title="Dicter le nom d'un employé"
                    @click="toggleDictation('assignee')"
                >
                    <Mic :size="13" />
                </button>
            </div>

            <div
                v-if="employees.length"
                class="assignees"
            >

                <button
                    v-for="employee in employees"
                    :key="employee.id"
                    type="button"
                    class="assignee-chip"
                    :class="{
                        selected: form.assigned_to_ids.includes(employee.id)
                    }"
                    @click="toggleAssignee(employee.id)"
                >

                    <span class="chip-avatar">
                        {{ employee.username.charAt(0).toUpperCase() }}
                    </span>

                    <span class="chip-name">
                        {{ employee.username }}
                    </span>

                    <Check
                        v-if="form.assigned_to_ids.includes(employee.id)"
                        :size="15"
                        class="chip-check"
                    />

                </button>

            </div>

            <p
                v-else
                class="no-employees"
            >
                Aucun employé dans l'entreprise.
            </p>

        </div>


        <!-- PRIORITE -->


        <div class="section">


            <h3>
                <Flag :size="18" class="section-icon" /> Priorité
                <button
                    type="button"
                    class="field-mic"
                    :class="{ active: dictationActive('priority') }"
                    :disabled="!speech.supported"
                    title="Dicter la priorité (ex : élevée, urgente, faible)"
                    @click="toggleDictation('priority')"
                >
                    <Mic :size="13" />
                </button>
            </h3>


            <select

                v-model="form.priority"

            >


                <option value="low">
                    Faible
                </option>


                <option value="medium">
                    Moyenne
                </option>


                <option value="high">
                    Élevée
                </option>


                <option value="urgent">
                    Urgente
                </option>


            </select>



        </div>







        <!-- PLANIFICATION -->


        <div class="section">


            <h3>
                <CalendarDays :size="18" class="section-icon" /> Planification
            </h3>



            <div class="grid">


                <div>

                    <div class="label-row">
                        <label>Date limite</label>
                        <button
                            type="button"
                            class="field-mic"
                            :class="{ active: dictationActive('due_date') }"
                            :disabled="!speech.supported"
                            title="Dicter l'échéance (ex : demain, vendredi, dans 3 jours)"
                            @click="toggleDictation('due_date')"
                        >
                            <Mic :size="13" />
                        </button>
                    </div>


                    <input

                        type="date"

                        v-model="form.due_date"

                    />


                </div>



                <div>

                    <div class="label-row">
                        <label>Heure</label>
                        <button
                            type="button"
                            class="field-mic"
                            :class="{ active: dictationActive('due_time') }"
                            :disabled="!speech.supported"
                            title="Dicter l'heure (ex : 14h30, quinze heures, midi)"
                            @click="toggleDictation('due_time')"
                        >
                            <Mic :size="13" />
                        </button>
                    </div>


                    <input

                        type="time"

                        v-model="form.due_time"

                    />


                </div>




            </div>





            <div class="duration">


                <label>
                    Durée estimée
                </label>


                <div class="counter">


                    <button

                        @click="decreaseDuration"

                    >

                        −

                    </button>



                    <span>

                        {{ formatDuration(form.estimated_duration) }}

                    </span>



                    <button

                        @click="increaseDuration"

                    >

                        +

                    </button>



                </div>


            </div>




        </div>






        <!-- OPTIONS -->


        <div class="section">


            <h3>
                <Settings2 :size="18" class="section-icon" /> Options
            </h3>



            <label class="favorite">


                <input

                    type="checkbox"

                    v-model="form.is_favorite"

                />


                Ajouter aux favoris


            </label>



        </div>







        <!-- FOOTER -->


        <div class="footer">


            <button

                class="cancel"

                @click="closeForm"

            >

                Annuler

            </button>




            <p
                v-if="errors.save"
                class="error save-error"
            >
                {{ errors.save }}
            </p>



            <button

                class="save"

                @click="saveTask"

                :disabled="loading"

            >

                {{loading ? "Enregistrement..." : "Enregistrer"}}


            </button>



        </div>



    </div>

</div>


</template>



<style scoped>

.overlay {
    position: fixed;
    inset: 0;
    background: rgba(5, 7, 13, 0.8);
    backdrop-filter: blur(6px);

    display: flex;
    align-items: center;
    justify-content: center;

    z-index: 9999;

    padding: 20px;
}


/* =========================================
   MODALE
========================================= */

.task-modal {

    width: min(950px, 100%);

    max-height: 90vh;

    overflow-y: auto;

    background: var(--surface);

    padding: 32px;

    border-radius: 28px;

    color: white;

    box-shadow:
        0 30px 80px rgba(0, 0, 0, .5);
}


/* =========================================
   HEADER
========================================= */

.modal-header {

    display: flex;

    justify-content: space-between;

    align-items: flex-start;

    gap: 20px;

    margin-bottom: 25px;
}


.modal-header h2 {

    font-size: 24px;

    font-weight: 800;

    margin: 0;

}


.modal-header p {

    color: var(--text);

    margin-top: 6px;

}


.close-btn {

    flex-shrink: 0;

    background: var(--surface-2);

    color: white;

    border: none;

    border-radius: 12px;

    width: 42px;

    height: 42px;

    cursor: pointer;

    font-size: 18px;
}


/* =========================================
   SECTIONS
========================================= */

.section {

    background: var(--surface-2);

    padding: 22px;

    border-radius: 20px;

    margin-bottom: 20px;
}


.section h3 {

    margin-top: 0;

    margin-bottom: 18px;

    color: var(--text-h);

    display: flex;

    align-items: center;

    gap: 10px;

}


.section-icon {

    color: var(--accent);

    flex-shrink: 0;

}


/* =========================================
   ASSIGNATION
========================================= */

.assignees {

    display: flex;

    flex-wrap: wrap;

    gap: 10px;

    margin-bottom: 15px;

}


.assignee-chip {

    display: inline-flex;

    align-items: center;

    gap: 9px;

    padding: 8px 14px 8px 8px;

    border-radius: 999px;

    border: 1px solid var(--border-strong);

    background: var(--surface-2);

    color: var(--text);

    font-size: 14px;

    font-weight: 500;

    cursor: pointer;

    transition: .2s;

}


.assignee-chip:hover {

    border-color: var(--accent);

    color: var(--text-h);

    transform: translateY(-1px);

}


.assignee-chip.selected {

    animation: scale-in .25s ease;

}


.assignee-chip.selected {

    background: var(--accent-soft);

    border-color: var(--accent-border);

    color: var(--text-h);

}


.chip-avatar {

    width: 28px;

    height: 28px;

    border-radius: 50%;

    display: flex;

    align-items: center;

    justify-content: center;

    background: var(--accent-strong);

    color: white;

    font-size: 12px;

    font-weight: 700;

    flex-shrink: 0;

}


.chip-check {

    color: var(--accent);

    flex-shrink: 0;

}


.no-employees {

    color: var(--text);

    font-size: 14px;

}


/* =========================================
   FORM
========================================= */

label {

    display: block;

    margin-bottom: 8px;

    color: #cbd5e1;

    font-weight: 600;
}


input,
textarea,
select {

    width: 100%;

    box-sizing: border-box;

    padding: 14px;

    border-radius: 14px;

    border: 1px solid transparent;

    background: #172033;

    color: white;

    margin-bottom: 15px;

    font-size: 15px;
}


input:focus,
textarea:focus,
select:focus {

    outline: none;

    border-color: var(--accent-strong);
}


textarea {

    min-height: 120px;

    resize: vertical;
}


/* =========================================
   GRILLE
========================================= */

.grid {

    display: grid;

    grid-template-columns: 1fr 1fr;

    gap: 20px;
}


/* =========================================
   CREATION
========================================= */

.create-box {

    margin-top: 20px;

    padding: 20px;

    background: #172033;

    border-radius: 18px;

    border: 1px solid #334155;
}


.create-btn {

    background: var(--accent-strong);

    color: white;

    border: none;

    padding: 12px 18px;

    border-radius: 12px;

    cursor: pointer;

    font-weight: 600;
}


/* =========================================
   DUREE
========================================= */

.duration {

    margin-top: 20px;
}


.counter {

    display: flex;

    align-items: center;

    justify-content: center;

    gap: 20px;
}


.counter button {

    width: 44px;

    height: 44px;

    border: none;

    border-radius: 10px;

    background: var(--accent-strong);

    color: white;

    font-size: 22px;

    cursor: pointer;
}


/* =========================================
   FAVORIS
========================================= */

.favorite {

    display: flex;

    align-items: center;

    gap: 10px;

    cursor: pointer;
}


.favorite input {

    width: auto;

    margin: 0;
}


/* =========================================
   FOOTER
========================================= */

.footer {

    display: flex;

    justify-content: flex-end;

    gap: 15px;

    margin-top: 10px;
}


.cancel,
.save {

    padding: 14px 25px;

    border: none;

    border-radius: 14px;

    cursor: pointer;

    font-weight: 700;
}


.cancel {

    background: #334155;

    color: white;
}


.save {

    background: var(--accent-strong);

    color: white;
}


.save:disabled {

    opacity: .6;

    cursor: not-allowed;
}


.error {

    display: block;

    color: #ef4444;

    margin-top: -8px;

    margin-bottom: 12px;
}


.save-error {

    margin: 0 0 10px;

    font-size: 13px;

    text-align: right;

    width: 100%;

}


.footer {

    flex-wrap: wrap;

}


.locked-project {

    display: flex;

    align-items: center;

    gap: 8px;

    padding: 12px 14px;

    border: 1px solid var(--accent-border, rgba(99, 102, 241, 0.4));

    border-radius: 11px;

    background: var(--accent-soft, rgba(99, 102, 241, 0.12));

    color: var(--text-h, #f8fafc);

    font-size: 13px;

    font-weight: 600;

}


.locked-tag {

    margin-left: auto;

    font-size: 10px;

    font-weight: 700;

    text-transform: uppercase;

    letter-spacing: 0.5px;

    color: var(--accent, #6366f1);

    background: var(--surface-2, #1e293b);

    padding: 3px 8px;

    border-radius: 999px;

}


/* =========================================
   TABLETTE
========================================= */

@media (max-width: 800px) {

    .grid {

        grid-template-columns: 1fr;
    }

}


/* =========================================
   MOBILE
========================================= */

@media (max-width: 600px) {

    .overlay {

        padding: 0;

        align-items: stretch;

    }


    .task-modal {

        width: 100%;

        max-height: 100dvh;

        height: 100dvh;

        border-radius: 0;

        padding: 20px 16px;

        padding-bottom: max(20px, env(safe-area-inset-bottom));

        overflow-y: auto;

        -webkit-overflow-scrolling: touch;

        box-sizing: border-box;
    }


    .modal-header {

        position: sticky;

        top: 0;

        z-index: 2;

        background: var(--surface);

        padding-bottom: 15px;

        margin-bottom: 15px;
    }


    .modal-header h2 {

        font-size: 21px;

    }


    .modal-header p {

        font-size: 13px;

    }


    .section {

        padding: 16px;

        border-radius: 16px;

        margin-bottom: 14px;
    }


    .section h3 {

        font-size: 16px;

    }


    input,
    textarea,
    select {

        font-size: 16px;

        padding: 13px;

    }


    textarea {

        min-height: 100px;

    }


    .footer {

        position: sticky;

        bottom: 0;

        background: var(--surface);

        padding: 15px 0 5px;

        flex-direction: column-reverse;

        gap: 10px;
    }


    .cancel,
    .save {

        width: 100%;

        min-height: 48px;

    }


    .counter {

        justify-content: space-between;

    }


    .counter button {

        width: 48px;

        height: 48px;

    }

}


/* =========================================
   PETIT TELEPHONE
========================================= */

@media (max-width: 380px) {

    .task-modal {

        padding: 16px 12px;

    }


    .section {

        padding: 14px;

    }


    .modal-header h2 {

        font-size: 19px;

    }

}

</style>

<style scoped>

.label-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
}

.label-row label {
    margin-bottom: 0;
}

.label-row input {
    flex: 1;
    min-width: 0;
}

.field-mic {
    flex-shrink: 0;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 26px;
    height: 26px;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text);
    cursor: pointer;
    transition: background .2s, color .2s, border-color .2s, box-shadow .2s;
}

.field-mic:hover:not(:disabled) {
    border-color: var(--accent-border);
    color: var(--accent);
}

.field-mic.active {
    background: #ef4444;
    border-color: #ef4444;
    color: white;
    animation: mic-pulse 1.2s ease-in-out infinite;
}

.field-mic:disabled {
    opacity: .4;
    cursor: not-allowed;
}

@keyframes mic-pulse {
    0%, 100% { box-shadow: 0 0 0 0 rgba(239, 68, 68, .45); }
    50% { box-shadow: 0 0 0 6px rgba(239, 68, 68, 0); }
}

.dictation-hint {
    display: flex;
    align-items: center;
    gap: 6px;
    margin: 0 0 14px;
    padding: 9px 12px;
    border-radius: 10px;
    border: 1px solid var(--accent-border);
    background: var(--accent-soft);
    color: var(--accent);
    font-size: 12px;
    font-weight: 600;
}

.dictation-hint.error,
.dictation-hint.denied {
    border-color: rgba(239, 68, 68, .4);
    background: rgba(239, 68, 68, .1);
    color: #f87171;
}

</style>