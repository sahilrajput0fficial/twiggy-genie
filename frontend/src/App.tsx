import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AuthModal } from "./components/AuthModal";
import { CartDrawer } from "./components/CartDrawer";
import { GenieDrawer } from "./components/GenieDrawer";
import { GenieFab } from "./components/GenieFab";
import { Header } from "./components/Header";
import { ReplaceCartDialog } from "./components/ReplaceCartDialog";
import { Toast } from "./components/Toast";
import { AppProvider } from "./context/AppContext";
import { DiscoverPage } from "./pages/DiscoverPage";
import { GeniePage } from "./pages/GeniePage";
import { OrderDetailPage } from "./pages/OrderDetailPage";
import { OrdersPage } from "./pages/OrdersPage";
import { ProfilePage } from "./pages/ProfilePage";
import { RestaurantPage } from "./pages/RestaurantPage";
import { TelemetryPage } from "./pages/TelemetryPage";

export default function App() {
  return (
    <BrowserRouter>
      <AppProvider>
        <div className="min-h-dvh bg-[var(--bg)] text-[var(--ink)]">
          <Header />
          <Routes>
            <Route path="/" element={<DiscoverPage />} />
            <Route path="/restaurants/:id" element={<RestaurantPage />} />
            <Route path="/genie" element={<GeniePage />} />
            <Route path="/orders" element={<OrdersPage />} />
            <Route path="/orders/:id" element={<OrderDetailPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/telemetry" element={<TelemetryPage />} />
          </Routes>
          <CartDrawer />
          <GenieDrawer />
          <GenieFab />
          <AuthModal />
          <ReplaceCartDialog />
          <Toast />
        </div>
      </AppProvider>
    </BrowserRouter>
  );
}
