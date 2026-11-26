"use client";

import {useEffect, useRef, useState} from "react";
import Image from "next/image";
import {CalendarDays, ChartNoAxesCombined, CheckCircle2, ClipboardCheck, FileLock2, Users} from "lucide-react";
import {Brand, BRAND} from "../components/brand";
import {useLandingMotion} from "../components/motion";
import {api} from "../lib/api";
import {metrikaGoal, startMetrika, stopMetrika} from "../lib/metrika";

const features = [
  [Users,"Спортсмены и группы","Храните составы групп и привязывайте к ним тренеров. Быстро находите нужного спортсмена."],
  [ClipboardCheck,"Запись и посещаемость","Клиенты записываются на занятия своей группы. Тренер видит записи и отмечает присутствие."],
  [FileLock2,"Документы спортсменов","Загружайте файлы в закрытый кабинет, проверяйте сроки и историю доступа."],
];

export default function Home() {
  const root = useRef(null);
  const formRef = useRef(null);
  const chain = useRef(Promise.resolve());
  const [config, setConfig] = useState(null);
  const [consent, setConsent] = useState(null);
  const [message, setMessage] = useState(null);
  const [pending, setPending] = useState(false);
  const [choiceBusy, setChoiceBusy] = useState(false);
  useLandingMotion(root);

  const track = (event) => {
    chain.current = chain.current.catch(() => {}).then(() => api("event", "POST", {event}));
    return chain.current.catch(() => {});
  };

  useEffect(() => {
    let active = true;
    api("session").then(async (value) => {
      if (!active) return;
      setConfig(value);
      if (!value.analytics) return;
      const choice = localStorage.getItem("sportadmin-analytics");
      if (choice === "yes" || choice === "no") {
        const enabled = choice === "yes";
        await api("analytics-choice", "POST", {enabled});
        if (!active) return;
        setConsent(enabled);
        if (enabled) {
          startMetrika(value.counter);
          track("visit");
        }
      } else setConsent("unset");
    }).catch(() => active && setMessage({error:true,text:"Сервис временно недоступен."}));
    return () => {active = false;};
  }, []);

  const choose = async (enabled) => {
    setChoiceBusy(true);
    try {
      await api("analytics-choice", "POST", {enabled});
      localStorage.setItem("sportadmin-analytics", enabled ? "yes" : "no");
      setConsent(enabled);
      if (enabled) {
        startMetrika(config?.counter);
        track("visit");
      } else stopMetrika(config?.counter);
    } catch (error) {setMessage({error:true,text:error.message});}
    finally {setChoiceBusy(false);}
  };

  const cta = () => {
    if (consent === true) {
      track("cta");
      metrikaGoal(config?.counter, "connect_click");
    }
  };

  const submit = async (event) => {
    event.preventDefault();
    setPending(true);
    setMessage(null);
    const form = new FormData(event.currentTarget);
    try {
      await chain.current.catch(() => {});
      await api("lead", "POST", {...Object.fromEntries(form),consent:form.get("consent") === "on"});
      if (consent === true) metrikaGoal(config?.counter, "lead_success");
      formRef.current?.reset();
      setMessage({error:false,text:"Заявка принята. Мы свяжемся с вами по указанной почте."});
    } catch (error) {setMessage({error:true,text:error.message});}
    finally {setPending(false);}
  };

  return <div className="public" ref={root}>
    <a className="skip-link" href="#main-content">К содержанию</a>
    <header className="site-header"><div className="site-wrap nav-row">
      <a href="/" aria-label={BRAND + " · Главная"}><Brand/></a>
      <nav aria-label="Главная навигация"><a href="#features">Возможности</a><a href="#analytics">Аналитика</a><a onClick={cta} href="#connection">Подключение</a></nav>
      <div className="public-auth"><a className="button secondary" href="/login">Войти</a><a className="button primary" href="/register">Регистрация</a></div>
    </div></header>
    <main id="main-content" tabIndex={-1}>
      <section className="public-hero">
        <div className="site-wrap hero">
          <div className="hero-copy">
            <p className="public-eyebrow" data-hero-copy><span/>Для клубов, секций и спортивных школ</p>
            <h1><span className="headline-mask"><span data-hero-title>Весь спортклуб.</span></span>{" "}<span className="headline-mask accent"><span data-hero-title>В одном кабинете.</span></span></h1>
            <p className="hero-description" data-hero-copy>Ведите составы групп, расписание, посещаемость и документы спортсменов. Руководитель видит, как работает клуб, а тренер знает, что у него по плану.</p>
            <div className="actions" data-hero-copy><a className="button primary" onClick={cta} href="#connection">Подключить клуб</a><a className="button secondary" href="#features">Возможности</a></div>
          </div>
          <figure className="hero-photo">
            <Image src="/media/club-training.webp" width={1440} height={1080} sizes="(max-width: 780px) 100vw, 50vw" fetchPriority="high" alt="Команда чирлидинга на тренировке в спортивном зале" />
            <figcaption className="hero-note"><span className="icon-tile"><CalendarDays size={21} aria-hidden="true"/></span><div><small>Пример расписания</small><b>Чирлидинг · Юниоры</b><span>18:00 · Зал 1</span></div></figcaption>
          </figure>
        </div>
      </section>

      <section id="features" className="site-wrap public-features" data-reveal-group>
        <div className="section-head" data-reveal><h2>Работа клуба без разрозненных таблиц</h2><p>Администратор управляет данными клуба. Тренер работает с назначенными ему группами.</p></div>
        <div className="feature-grid">{features.map(([Icon,title,description]) =>
          <article key={title} data-reveal><span className="icon-tile"><Icon size={24} aria-hidden="true"/></span><h3>{title}</h3><p>{description}</p></article>
        )}</div>
      </section>

      <section id="analytics" className="site-wrap public-analytics" data-reveal-group>
        <div className="analytics-story" data-reveal>
          <div><span className="icon-tile"><ChartNoAxesCombined size={25} aria-hidden="true"/></span><h2>От первого визита до заявки</h2><p>Подключите Яндекс Метрику и Директ, чтобы видеть источники трафика, расходы и конверсии. Выберите нужный период в кабинете.</p></div>
          <ol aria-label="Воронка подключения"><li><span>1</span>Визит на сайт</li><li><span>2</span>Клик по кнопке подключения</li><li><span>3</span>Заявка принята</li></ol>
        </div>
      </section>

      <section className="site-wrap connection" id="connection" aria-labelledby="connection-title">
        <div><h2 id="connection-title">Подключить клуб</h2><p>Оставьте контакт для обсуждения подключения вашей организации.</p>{config?.demo && <p className="demo-line">В демонстрационной версии используйте вымышленные данные.</p>}</div>
        {config?.leads ? <form ref={formRef} onSubmit={submit} className="stack">
          <label>Имя<input name="name" maxLength="100" required autoComplete="given-name" placeholder="Ваше имя"/></label>
          <label>Спортивная организация<input name="organization" maxLength="120" required autoComplete="organization" placeholder="Название клуба"/></label>
          <label>Электронная почта<input name="email" type="email" required autoComplete="email" placeholder="name@example.ru"/></label>
          <label className="checkbox"><input name="consent" type="checkbox" required/><span>Даю <a href={config.consent} target="_blank" rel="noreferrer">согласие на обработку данных для ответа на заявку</a>.</span></label>
          <button className="button primary" disabled={pending}>{pending ? "Отправляем…" : "Отправить заявку"}</button>
          {message && <div role={message.error ? "alert" : "status"} className={"notice " + (message.error ? "error" : "success")}>{!message.error && <CheckCircle2 size={19} aria-hidden="true"/>}{message.text}</div>}
        </form> : <div role="status" className="notice">{message?.text || (config ? "Форма подключения временно недоступна." : "Подготавливаем форму подключения…")}</div>}
        <noscript><p>Для отправки заявки включите JavaScript.</p></noscript>
      </section>
    </main>
    <footer className="site-footer"><div className="site-wrap nav-row">
      <a href="/" aria-label={BRAND + " · Главная"}><Brand/></a><a href={config?.policy || "/privacy"}>Обработка данных</a>
      {config?.analytics && <button className="text-button" onClick={() => setConsent("unset")}>Настройки аналитики</button>}
    </div></footer>
    {consent === "unset" && <aside className="cookie" aria-label="Настройки аналитики"><div><b>Аналитика посещений</b><p>Разрешить сбор статистики? Выбор можно изменить внизу страницы.</p></div><button className="button secondary" disabled={choiceBusy} onClick={() => choose(false)}>Отклонить</button><button className="button primary" disabled={choiceBusy} onClick={() => choose(true)}>Разрешить</button></aside>}
  </div>;
}
