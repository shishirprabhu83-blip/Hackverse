import axios, { AxiosError, InternalAxiosRequestConfig } from "axios";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "/api/v1";

const ACCESS_TOKEN_KEY = "ld_access_token";
const REFRESH_TOKEN_KEY = "ld_refresh_token";

export const tokenStorage = {
  getAccessToken: (): string | null => localStorage.getItem(ACCESS_TOKEN_KEY),
  getRefreshToken: (): string | null => localStorage.getItem(REFRESH_TOKEN_KEY),
  setTokens: (access: string, refresh: string): void => {
    localStorage.setItem(ACCESS_TOKEN_KEY, access);
    localStorage.setItem(REFRESH_TOKEN_KEY, refresh);
  },
  clear: (): void => {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
  },
};

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
  timeout: 30000,
});

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = tokenStorage.getAccessToken();
  if (token && config.headers) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

let isRefreshing = false;
let pendingQueue: Array<{
  resolve: (token: string) => void;
  reject: (err: unknown) => void;
}> = [];

const flushQueue = (error: unknown, token: string | null = null) => {
  pendingQueue.forEach((p) => {
    if (error) {
      p.reject(error);
    } else if (token) {
      p.resolve(token);
    }
  });
  pendingQueue = [];
};

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as
      | (InternalAxiosRequestConfig & { _retry?: boolean })
      | undefined;

    if (
      error.response?.status === 401 &&
      originalRequest &&
      !originalRequest._retry &&
      !originalRequest.url?.includes("/auth/login") &&
      !originalRequest.url?.includes("/auth/register") &&
      !originalRequest.url?.includes("/auth/refresh")
    ) {
      const refreshToken = tokenStorage.getRefreshToken();
      if (!refreshToken) {
        tokenStorage.clear();
        return Promise.reject(error);
      }

      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          pendingQueue.push({
            resolve: (newToken: string) => {
              if (originalRequest.headers) {
                originalRequest.headers.Authorization = `Bearer ${newToken}`;
              }
              resolve(apiClient(originalRequest));
            },
            reject,
          });
        });
      }

      originalRequest._retry = true;
      isRefreshing = true;

      try {
        const res = await axios.post(`${API_BASE_URL}/auth/refresh`, {
          refresh_token: refreshToken,
        });
        const newAccess: string = res.data.access_token;
        const newRefresh: string = res.data.refresh_token;
        tokenStorage.setTokens(newAccess, newRefresh);
        flushQueue(null, newAccess);
        if (originalRequest.headers) {
          originalRequest.headers.Authorization = `Bearer ${newAccess}`;
        }
        return apiClient(originalRequest);
      } catch (refreshErr) {
        flushQueue(refreshErr, null);
        tokenStorage.clear();
        window.dispatchEvent(new CustomEvent("ld-auth-expired"));
        return Promise.reject(refreshErr);
      } finally {
        isRefreshing = false;
      }
    }

    return Promise.reject(error);
  }
);

export function extractApiErrorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as
      | {
          detail?: string;
          error?: {
            message?: string;
            details?: {
              errors?: Array<string | { msg?: string; loc?: unknown[] }>;
            };
          };
        }
      | undefined;

    if (data?.error?.message) {
      const extraErrors = data.error.details?.errors;
      if (Array.isArray(extraErrors) && extraErrors.length > 0) {
        const formatted = extraErrors
          .slice(0, 3)
          .map((item) =>
            typeof item === "string" ? item : item.msg || JSON.stringify(item)
          )
          .join("; ");
        return `${data.error.message} (${formatted})`;
      }
      return data.error.message;
    }

    if (typeof data?.detail === "string") {
      return data.detail;
    }

    if (
      (err.response?.status === 404 || err.response?.status === 405) &&
      typeof err.response?.data === "string"
    ) {
      return "FastAPI backend is not connected at this URL. Host the backend API and set VITE_API_BASE_URL to enable login, simulation, and AI features.";
    }

    if (err.code === "ERR_NETWORK") {
      return "Unable to reach the FastAPI backend. Ensure the API server is running and CORS is configured.";
    }

    return err.message || "An unexpected API error occurred.";
  }

  if (err instanceof Error) {
    return err.message;
  }
  return "An unknown error occurred.";
}
