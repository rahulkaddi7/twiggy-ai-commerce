import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import Genie from "./pages/Genie";
import Login from "./pages/Login";
import Signup from "./pages/Signup";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/signup" element={<Signup />} />
        <Route path="/genie" element={<Genie />} />
        <Route path="*" element={<Navigate to="/genie" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
