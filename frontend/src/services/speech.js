import { ref } from "vue";

/**
 * Dictée vocale réutilisable (Web Speech API, fr-FR).
 * Un seul micro actif à la fois.
 */
export function useSpeechRecognition() {
    const supported =
        typeof window !== "undefined" &&
        ("SpeechRecognition" in window || "webkitSpeechRecognition" in window);

    const state = ref("idle"); // idle | listening | processing | error | denied
    const message = ref("");
    const interim = ref("");

    let recognition = null;
    let currentHandlers = {};

    function _setState(value, text = "") {
        state.value = value;
        message.value = text;
    }

    function start(handlers = {}) {
        if (!supported) {
            _setState(
                "error",
                "La reconnaissance vocale n'est pas prise en charge par ce navigateur."
            );
            return false;
        }

        stop();

        const SpeechRecognition =
            window.SpeechRecognition || window.webkitSpeechRecognition;

        recognition = new SpeechRecognition();
        recognition.lang = "fr-FR";
        recognition.interimResults = true;
        recognition.continuous = false;
        recognition.maxAlternatives = 1;

        currentHandlers = handlers;
        interim.value = "";
        _setState("listening");

        recognition.onresult = (event) => {
            let interimText = "";
            let finalText = "";

            for (let i = event.resultIndex; i < event.results.length; i++) {
                const result = event.results[i];
                const transcript = result[0].transcript.trim();

                if (result.isFinal) {
                    finalText += transcript + " ";
                } else {
                    interimText += transcript;
                }
            }

            interim.value = interimText.trim();

            if (finalText.trim()) {
                _setState("processing");
                currentHandlers.onFinal?.(finalText.trim());
            }
        };

        recognition.onerror = (event) => {
            if (event.error === "not-allowed" || event.error === "service-not-allowed") {
                _setState("denied", "Autorisez le microphone pour utiliser la dictée vocale.");
            } else if (event.error !== "aborted") {
                _setState("error", "La reconnaissance vocale a échoué. Réessayez ou saisissez manuellement.");
            }

            currentHandlers.onError?.(event.error);
        };

        recognition.onend = () => {
            const wasListening = state.value === "listening" || state.value === "processing";

            if (state.value === "listening") {
                _setState("idle");
            } else if (state.value === "processing") {
                _setState("idle", "Texte dicté. Vous pouvez corriger avant d'enregistrer.");
            }

            if (wasListening) {
                currentHandlers.onEnd?.();
            }
        };

        try {
            recognition.start();
            return true;
        } catch {
            _setState("error", "Impossible de démarrer le microphone.");
            return false;
        }
    }

    function stop() {
        if (recognition) {
            try {
                recognition.stop();
            } catch {
                // déjà arrêté
            }
            recognition = null;
        }
    }

    return {
        supported,
        state,
        message,
        interim,
        start,
        stop,
    };
}
