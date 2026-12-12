# The Logic Detective — Frontend

React + TypeScript + Vite + Tailwind CSS + React Flow + Recharts frontend for **The Logic Detective – Automated Digital Circuit Verification System**.

## Tech Stack
- **Framework:** React 18 + Vite 6 + TypeScript
- **Styling:** Tailwind CSS 3
- **Circuit Canvas:** React Flow (`@xyflow/react` v12)
- **Routing:** React Router v6
- **API Client:** Axios (with JWT Bearer & automatic refresh token interceptor)
- **Data Visualization:** Recharts

## Folder Structure
```text
frontend/
├── .env.example
├── index.html
├── package.json
├── postcss.config.js
├── tailwind.config.js
├── tsconfig.json
├── vite.config.ts
└── src/
    ├── api/                  # Axios client & typed API modules
    ├── components/
    │   ├── common/           # AppShell, ProtectedRoute, AlertBanner, MetricCard
    │   ├── designer/         # React Flow canvas, custom gate SVG nodes, palette
    │   └── workbench/        # Simulation, Truth Table, Verification, Faults, Optimize, Timing
    ├── context/              # AuthContext
    ├── pages/                # Landing, Login, Register, Dashboard, Designer, Analytics, History, Profile
    ├── types/                # TypeScript API contracts
    ├── utils/                # Bidirectional React Flow <-> CircuitDefinition JSON converter
    ├── App.tsx
    ├── index.css
    └── main.tsx
```

## Setup Instructions

1. **Configure environment variables**
   ```bash
   cd frontend
   cp .env.example .env
   # Ensure VITE_API_BASE_URL points to your running FastAPI server (default: http://localhost:8000/api/v1)
   ```

2. **Install Node.js dependencies**
   ```bash
   npm install
   ```

3. **Run the development server**
   ```bash
   npm run dev
   ```
   Open `http://localhost:5173`.

4. **Production build**
   ```bash
   npm run build
   ```
