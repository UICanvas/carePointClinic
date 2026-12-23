import { useAuth } from "./auth";
import { Layout } from "./components/Layout";
import { AdminDashboard } from "./pages/AdminDashboard";
import { ClinicianDashboard } from "./pages/ClinicianDashboard";
import { Login } from "./pages/Login";
import { PatientDashboard } from "./pages/PatientDashboard";
import { PatientDetail } from "./pages/PatientDetail";
import { useHashRoute } from "./useHashRoute";

export default function App() {
  const { user } = useAuth();
  const route = useHashRoute();
  let page;
  if (!user) page = <Login />;
  else if (user.role === "patient") page = <PatientDashboard />;
  else if (user.role === "admin") page = <AdminDashboard />;
  else {
    const m = /^\/patients\/(\d+)$/.exec(route);
    page = m?.[1] ? <PatientDetail id={Number(m[1])} /> : <ClinicianDashboard />;
  }
  return <Layout>{page}</Layout>;
}
