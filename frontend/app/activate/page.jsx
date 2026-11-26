"use client";

import Link from "next/link";
import {useEffect, useState} from "react";
import {KeyRound} from "lucide-react";
import {AccessFrame} from "../../components/access-frame";
import {api} from "../../lib/api";

export default function Activate() {
  const [token,setToken] = useState("");
  const [session,setSession] = useState(null);
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  const [done,setDone] = useState(false);
  useEffect(() => {
    setToken(window.location.hash.slice(1));
    api("session").then(setSession).catch(error => setError(error.message));
  },[]);
  const valid = /^[A-Za-z0-9_-]{43}$/.test(token);
  const client = session?.user?.role === "client";

  const submit = async event => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const username = form.get("username");
    const password = form.get("password");
    if (!client && password !== form.get("confirmation")) {
      setError("Пароли не совпадают.");
      return;
    }
    setBusy(true);setError("");
    try {
      await api("client/activate","POST",{token,username,password});
      window.history.replaceState(window.history.state,"",window.location.pathname);
      setDone(true);
    } catch (failure) {setError(failure.message);}
    finally {setBusy(false);}
  };

  return <AccessFrame mode="register">
    <span className="icon-tile"><KeyRound size={22} aria-hidden="true"/></span>
    <h1>Приглашение в клуб</h1>
    {error && <div role="alert" className="notice error">{error}</div>}
    {done ? <><p role="status" className="notice success">{client ? "Клуб подключён к вашему аккаунту. Карточка спортсмена доступна в расписании." : "Кабинет активирован. Войдите с выбранным логином и паролем."}</p>
      <a className="button primary" href={client ? "/cabinet/my-clubs" : "/login"}>{client ? "Мои клубы" : "Войти в кабинет"}</a></> :
      !session ? !error && <p role="status">Открываем приглашение…</p> :
      !valid ? <p role="alert">Откройте полную ссылку от администратора или попросите новое приглашение.</p> :
      session.user && !client ? <div className="stack"><p>Сейчас вы вошли как {session.user.name}. Для подключения нужен клиентский аккаунт.</p>
        <button type="button" className="button secondary" disabled={busy} onClick={async () => {
          setBusy(true);setError("");
          try {await api("logout","POST");setSession({...session,user:null});}
          catch (failure) {setError(failure.message);}
          finally {setBusy(false);}
        }}>Выйти из текущего аккаунта</button></div> :
      <form className="stack" onSubmit={submit}>
        <p className="access-intro">{client ? "Добавьте карточку спортсмена к аккаунту «" + session.user.name + "»." : "Задайте логин и пароль или подключите карточку к существующему аккаунту."}</p>
        {!client && <>
          <label>Логин<input name="username" autoComplete="username" required minLength={3} maxLength={150}/></label>
          <label>Пароль<input name="password" type="password" autoComplete="new-password" required minLength={12} maxLength={256} aria-describedby="invite-password-length"/></label>
          <small className="muted" id="invite-password-length">Не менее 12 символов.</small>
          <label>Повторите пароль<input name="confirmation" type="password" autoComplete="new-password" required minLength={12} maxLength={256}/></label>
        </>}
        <button className="button primary" disabled={busy}>{busy ? "Подключаем…" : client ? "Подключить клуб" : "Создать аккаунт"}</button>
        {!client && <p className="access-foot">Уже есть аккаунт? <Link href={"/login#invite-" + token}>Войти и подключить клуб</Link></p>}
      </form>}
  </AccessFrame>;
}
