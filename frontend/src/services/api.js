import axios from "axios";

const api = axios.create({
  baseURL: "/api/",
  headers: {
    "Content-Type": "application/json",
  },
});

let refreshPromise = null;

function getToken() {
  return (
    localStorage.getItem("access") ||
    localStorage.getItem("access_token")
  );
}

function setTokens(access, refresh) {
  localStorage.setItem("access", access);
  localStorage.setItem("refresh", refresh);
}

function clearTokens() {
  localStorage.removeItem("access");
  localStorage.removeItem("refresh");
  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");
}

async function refreshAccessToken() {
  const refresh = localStorage.getItem("refresh");

  if (!refresh) {
    return null;
  }

  const { data } = await axios.post("/api/auth/refresh/", {
    refresh,
  });

  setTokens(data.access, data.refresh || refresh);

  return data.access;
}

api.interceptors.request.use(
  (config) => {
    const token = getToken();

    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }

    const space = localStorage.getItem("active_space");

    if (space) {
      config.params = {
        ...(config.params || {}),
        space,
      };
    }

    return config;
  },
  (error) => Promise.reject(error)
);

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;

    if (
      error.response?.status !== 401 ||
      originalRequest?.url?.includes("auth/") ||
      originalRequest?._retry
    ) {
      return Promise.reject(error);
    }

    originalRequest._retry = true;

    try {
      refreshPromise = refreshPromise || refreshAccessToken();
      const access = await refreshPromise;
      refreshPromise = null;

      if (!access) {
        return Promise.reject(error);
      }

      originalRequest.headers.Authorization = `Bearer ${access}`;
      return api(originalRequest);
    } catch (refreshError) {
      refreshPromise = null;
      clearTokens();
      window.location.href = "/login";
      return Promise.reject(refreshError);
    }
  }
);

export default api;
