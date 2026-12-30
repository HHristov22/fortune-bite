import { Link, Outlet } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { Winter } from "./Winter";
import { Snowfall } from "./Snowfall";
import { Logo } from "../../shared/components/Logo";

export function Home() {
  return (
    <main className="welcome">
      <Winter />
      <div className="intro">
        <h1>
          <Logo />
        </h1>
        <p className="tagline">One bite. One fortune.</p>
        <p className="motto">Коледни късмети</p>
        <div className="actions">
          <Link
            to="/login"
            state={{ trigger: "login" }}
            id="login-link"
            className="btn"
            aria-haspopup="dialog"
          >
            Вход <ArrowRight />
          </Link>
          <Link
            to="/register"
            state={{ trigger: "register" }}
            id="register-link"
            className="btn secondary"
            aria-haspopup="dialog"
          >
            Създай акаунт
          </Link>
        </div>
      </div>
      <Snowfall />
      <Outlet />
    </main>
  );
}
