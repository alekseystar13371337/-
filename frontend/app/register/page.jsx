"use client";

import Link from "next/link";
import {useEffect, useRef, useState} from "react";
import {useRouter} from "next/navigation";
import {Check, Eye, EyeOff} from "lucide-react";
import {AccessFrame} from "../../components/access-frame";
import {ClubPicker} from "../../components/club-picker";
import {api} from "../../lib/api";

export default function Register() {
  const router = useRouter();
  const title = useRef(null);
  const [stage,setStage] = useState(1);
  const [config,setConfig] = useState(null);
  const [clubs,setClubs] = useState([]);
  const [club,setClub] = useState(null);
  const [name,setName] = useState("");
  const [username,setUsername] = useState("");
  const [show,setShow] = useState(false);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  useEffect(() => {
    let active = true;
    Promise.all([api("session"),api("clubs/directory")]).then(([session,directory]) => {
      if (active) {setConfig(session);setClubs(directory.items);}
    }).catch(error => active && setError(error.message));
    return () => {active = false;};
  },[]);
  const goto = next => {setError("");setStage(next);requestAnimationFrame(() => title.current?.focus());};
  const current = clubs.find(item => item.id === club);

  async function submit(event) {
    event.preventDefault();
    if (stage === 1) {
      if (current) goto(2);
      return;
    }
    const form = new FormData(event.currentTarget);
    if (form.get("password") !== form.get("confirmation")) {setError("Пароли не совпадают.");return;}
    setBusy(true);setError("");
    try {
      await api("client/register","POST",{club,name,username,password:form.get("password"),consent:form.get("consent") === "on"});
      router.replace("/cabinet/my-clubs");
    } catch (failure) {setError(failure.message);setBusy(false);}
  }

  return <AccessFrame mode="register">
    <h1>Создать аккаунт</h1>
    <p className="access-intro">Выберите клуб, где вы занимаетесь. После подтверждения клуба откроется запись на тренировки.</p>
    {error && <div role="alert" className="notice error">{error}</div>}
    {!config ? !error && <p role="status">Загружаем каталог…</p> : !config.signup ?
      <p className="notice">Самостоятельная регистрация закрыта. Попросите администратора клуба выдать приглашение.</p> :
      config.user ? <div className="stack"><p>Сейчас вы вошли как {config.user.name}.</p>
        <button type="button" className="button primary" disabled={busy} onClick={async () => {
          setBusy(true);setError("");
          try {await api("logout","POST");setConfig({...config,user:null});}
          catch (failure) {setError(failure.message);}
          finally {setBusy(false);}
        }}>Выйти и зарегистрироваться</button>
        <Link className="button secondary" href={config.user.role === "client" ? "/cabinet/my-clubs" : "/cabinet"}>{config.user.role === "client" ? "Мои клубы" : "Открыть кабинет"}</Link>
      </div> : <form className="stack signup-form" onSubmit={submit}>
      <ol className="signup-steps" aria-label="Этапы регистрации">
        <li aria-current={stage===1 ? "step" : undefined}><span>{stage===2 ? <Check size={16} aria-label="Готово"/> : "1"}</span>Ваш клуб</li>
        <li aria-current={stage===2 ? "step" : undefined}><span>2</span>Данные аккаунта</li>
      </ol>
      <h2 ref={title} tabIndex={-1}>{stage === 1 ? "В каком клубе вы занимаетесь?" : "Данные для входа"}</h2>
      {stage === 1 ? <>
        <ClubPicker clubs={clubs} selected={club} onSelect={setClub}/>
        <button className="button primary" disabled={!current}>Продолжить</button>
        <p className="muted">Клуба нет в списке? Попросите администратора прислать приглашение.</p>
      </> : <>
        <div className="signup-choice"><span>{current?.name}</span><button type="button" className="text-button" onClick={() => goto(1)}>Изменить</button></div>
        <label>Имя и фамилия<input name="name" autoComplete="name" minLength={2} maxLength={120} value={name} onChange={event => setName(event.target.value)} required/></label>
        <label>Логин<input name="username" autoComplete="username" minLength={3} maxLength={150} value={username} onChange={event => setUsername(event.target.value)} required/></label>
        <div className="signup-password"><label htmlFor="signup-password">Пароль</label><span className="password-field"><input id="signup-password" name="password" type={show ? "text" : "password"} autoComplete="new-password" minLength={12} maxLength={256} aria-describedby="signup-password-hint" required/>
          <button type="button" className="icon-button" aria-label={show ? "Скрыть пароль" : "Показать пароль"} onClick={() => setShow(!show)}>{show ? <EyeOff size={19}/> : <Eye size={19}/>}</button></span></div>
        <small id="signup-password-hint" className="muted">Не менее 12 символов.</small>
        <label>Повторите пароль<input name="confirmation" type={show ? "text" : "password"} autoComplete="new-password" minLength={12} maxLength={256} required/></label>
        <label className="checkbox"><input name="consent" type="checkbox" required/><span>Даю <a href={config.signup_consent} target="_blank" rel="noreferrer">согласие на обработку данных для подключения к клубу</a>.</span></label>
        <button className="button primary" disabled={busy}>{busy ? "Создаём аккаунт…" : "Зарегистрироваться"}</button>
      </>}
    </form>}
    <p className="access-foot">Уже есть аккаунт? <Link href="/login">Войти</Link></p>
  </AccessFrame>;
}
