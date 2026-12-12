import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./components/common/ProtectedRoute";
import { AgentProvider } from "./context/AgentContext";
import { AuthProvider } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { AgentSettingsPage } from "./pages/AgentSettingsPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DesignerWorkspacePage } from "./pages/DesignerWorkspacePage";
import { EEELabPage } from "./pages/EEELabPage";
import { EEELearningPage } from "./pages/EEELearningPage";
import { HistoryPage } from "./pages/HistoryPage";
import { LandingPage } from "./pages/LandingPage";
import { LoginPage } from "./pages/LoginPage";
import { ProfilePage } from "./pages/ProfilePage";
import { RegisterPage } from "./pages/RegisterPage";

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter basename={import.meta.env.BASE_URL}>
          <AgentProvider>
            <Routes>
              <Route path="/" element={<LandingPage />} />
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />

              <Route
                path="/dashboard"
                element={
                  <ProtectedRoute>
                    <DashboardPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/designer"
                element={
                  <ProtectedRoute>
                    <DesignerWorkspacePage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/designer/:circuitId"
                element={
                  <ProtectedRoute>
                    <DesignerWorkspacePage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/eee-lab"
                element={
                  <ProtectedRoute>
                    <EEELabPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/eee-lab/:circuitId"
                element={
                  <ProtectedRoute>
                    <EEELabPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/eee-lab/shared/:shareToken"
                element={
                  <ProtectedRoute>
                    <EEELabPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/eee-learning"
                element={
                  <ProtectedRoute>
                    <EEELearningPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/analytics"
                element={
                  <ProtectedRoute>
                    <AnalyticsPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/history"
                element={
                  <ProtectedRoute>
                    <HistoryPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/agent-settings"
                element={
                  <ProtectedRoute>
                    <AgentSettingsPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/profile"
                element={
                  <ProtectedRoute>
                    <ProfilePage />
                  </ProtectedRoute>
                }
              />

              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </AgentProvider>
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
};

export default App;
