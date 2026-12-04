import type { Metadata } from "next";
import Link from "next/link";
import Panda from "../components/Panda";
import LoginForm from "./LoginForm";

export const metadata: Metadata = { title: "Masuk · STucil" };

export default function LoginPage() {
  return (
    <main className="sp-page">
      <Link href="/" className="sp-btn sp-paper sp-login-back">
        &lt; BERANDA
      </Link>
      <div className="sp-login">
        <Panda className="sp-login-panda" />
        <LoginForm />
      </div>
      <div className="sp-grass" />
    </main>
  );
}
