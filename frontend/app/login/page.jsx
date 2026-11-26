"use client";

import Link from "next/link";
import {useRouter} from "next/navigation";
import {useEffect, useState} from "react";
import {LockKeyhole} from "lucide-react";
import {api} from "../../lib/api";
import {AccessFrame} from "../../components/access-frame";

function accountRoute(role, hasClub) {
  if (role !== "client") return "/cabinet";
  const invitation = /^#invite-([A-Za-z0-9_-]{43})$/.exec(window.location.hash);
  if (invitation) return "/activate#" + invitation[1];
  return hasClub ? "/cabinet/bookings" : "/cabinet/my-clubs";
}

export default function Login() {
  const router = useRouter();
  const [configuration, setConfiguration] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api("session").then(result => result.user ? router.replace(accountRoute(result.user.role,Boolean(result.user.club_id))) : setConfiguration(result)).catch(e => setError(e.message));
  }, [router]);
  const signIn = async (values) => {
    setBusy(true);
    setError("");
    try {
      const result = await api("login", "POST", values);
      router.replace(accountRoute(result.role,result.has_club));
    } catch (err) { setError(err.message); setBusy(false); }
  };
  return <AccessFrame mode="login">
    <span className="icon-tile"><LockKeyhole size={22} aria-hidden="true"/></span>
    <h1>Вход в кабинет</h1>
    <p className="access-intro">Откройте свой кабинет, чтобы выбрать клуб и записаться на тренировку.</p>
    <form className="stack" onSubmit={e => {e.preventDefault(); signIn(Object.fromEntries(new FormData(e.currentTarget)));}}>
      <label>Логин<input name="username" required maxLength="150" autoComplete="username"/></label>
      <label>Пароль<input name="password" type="password" required autoComplete="current-password"/></label>
      {error && <div role="alert" className="notice error">{error}</div>}
      <button className="button primary" disabled={busy}>{busy ? "Входим…" : "Войти"}</button>
    </form>
    {configuration?.demo && <div className="demo-login"><span>Демо с вымышленными данными</span><div>
      <button className="button secondary" disabled={busy} onClick={() => signIn({username:"demo",password:"SportDemo2026!"})}>Администратор</button>
      <button className="button secondary" disabled={busy} onClick={() => signIn({username:"coach",password:"CoachDemo2026!"})}>Тренер</button>
      <button className="button secondary" disabled={busy} onClick={() => signIn({username:"demo_client",password:"ClientDemo2026!"})}>Клиент</button>
      <button className="button secondary" disabled={busy} onClick={() => signIn({username:"demo_vector",password:"VectorDemo2026!"})}>Администратор «Вектор»</button>
    </div></div>}
    <p className="access-foot">Впервые здесь? <Link href="/register">Зарегистрироваться</Link></p>
  </AccessFrame>;
}
