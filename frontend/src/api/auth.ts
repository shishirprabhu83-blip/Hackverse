import { apiClient } from "./client";
import { TokenResponse, UserResponse } from "../types/api";

export const authApi = {
  register: async (payload: {
    email: string;
    username: string;
    password: string;
    full_name: string;
  }): Promise<TokenResponse> => {
    const { data } = await apiClient.post<TokenResponse>("/auth/register", payload);
    return data;
  },

  login: async (payload: {
    username_or_email: string;
    password: string;
  }): Promise<TokenResponse> => {
    const { data } = await apiClient.post<TokenResponse>("/auth/login", payload);
    return data;
  },

  getMe: async (): Promise<UserResponse> => {
    const { data } = await apiClient.get<UserResponse>("/auth/me");
    return data;
  },
};
