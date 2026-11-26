"use client";

import {useEffect, useRef, useState} from "react";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {Activity, BarChart3, Building2, CalendarCheck2, CalendarDays, ClipboardCheck, FileCheck2, Gauge, Inbox, Layers3, LogOut, Menu, Search, Settings, UserRound, Users} from "lucide-react";
import {Brand, BRAND} from "../../components/brand";
import {useWorkspaceMotion} from "../../components/motion";
import {api, dateLabel, format} from "../../lib/api";
import {routeFor, sections} from "../../lib/sections";
import {Documents, Journal, Leads, Records} from "./operations";
import {Bookings} from "./bookings";
import {ClientClubs, ClubAdmin} from "./clubs";
import {Integrations, Marketing} from "./marketing";
import {Subscriptions} from "./subscriptions";
import {Bars, Card, Empty, Metric, Modal, useData} from "./ui";

const navigation = [
  ["Рабочий стол", [["overview",Gauge],["my-clubs",Building2]]],
  ["Спортивный клуб", [["athletes",Users],["coaches",UserRound],["groups",Layers3],["trainings",CalendarDays],["bookings",CalendarCheck2],["attendance",ClipboardCheck],["subscriptions",Activity],["documents",FileCheck2],["client-requests",Inbox]]],
  ["Продвижение клуба", [["club-marketing",BarChart3],["club-integrations",Settings]]],
  ["Платформа", [["leads",Inbox],["marketing",BarChart3],["integrations",Settings]]],
];
const links = navigation.flatMap(([,items]) => items);

function allowed(id, user) {
  if (user.role === "client") return id === "my-clubs" || (["bookings","subscriptions"].includes(id) && Boolean(user.club_id));
  if (id === "my-clubs") return false;
  const access = sections[id].access;
  return !access || (user.role === "admin" && (access === "admin" || user.platform));
}

function ClubNav({user, section, onNavigate}) {
  return <nav aria-label="Разделы кабинета">
    {navigation.map(([label,items]) => {
      const visible = items.filter(([id]) => allowed(id,user));
      return visible.length > 0 && <div className="nav-group" key={label}>
        <p>{label}</p>{visible.map(([id,Icon]) => (
          <Link key={id} href={routeFor(id)} onClick={onNavigate} aria-current={section === id ? "page" : undefined}><Icon size={18} aria-hidden="true"/>{sections[id].label}</Link>
        ))}
      </div>;
    })}
  </nav>;
}

function UserNav({user, exit, leaving}) {
  const labels = {admin:"Администратор",coach:"Тренер",client:"Клиент"};
  return <div className="sidebar-user">
    <span className="avatar" aria-hidden="true">{user.name.slice(0,1)}</span>
    <b title={user.name}>{user.name}</b>
    <small>{labels[user.role]}</small>
    <button className="icon-button" type="button" aria-label="Выйти из кабинета" title="Выйти из кабинета" onClick={exit} disabled={leaving}><LogOut size={18} aria-hidden="true"/></button>
  </div>;
}

function SectionSearch({user, close}) {
  const [query, setQuery] = useState("");
  const normalized = query.toLocaleLowerCase("ru").trim().replaceAll("ё","е");
  const list = links.filter(([id]) => {
    if (!allowed(id,user)) return false;
    const item = sections[id];
    const haystack = [item.title,item.label,item.keywords].filter(Boolean).join(" ").toLocaleLowerCase("ru").replaceAll("ё","е");
    return normalized.split(/\s+/).every(word => haystack.includes(word));
  });

  return <Modal title="Найти раздел" close={close} className="search-modal">
    <label className="search-field"><Search size={18} aria-hidden="true"/><span className="sr-only">Поиск по разделам</span><input placeholder="Например, документы или Яндекс" value={query} data-dialog-focus onChange={event => setQuery(event.target.value)}/></label>
    <div className="search-results" aria-label="Найденные разделы">
      {list.length ? list.map(([id,Icon]) => <Link key={id} href={routeFor(id)} onClick={close}><span className="icon-tile"><Icon size={17} aria-hidden="true"/></span><span><strong>{sections[id].title}</strong><small>{sections[id].description}</small></span></Link>) :
        <p role="status" className="empty">Разделы не найдены. Измените запрос.</p>}
    </div>
  </Modal>;
}

function Dashboard({user}) {
  const {value, error, reload} = useData("dashboard");
  if (!value) return <Empty error={error} retry={reload}/>;
  return <>
    <div className="quick-actions" aria-label="Быстрые действия">
      <Link className="button primary" href="/cabinet/attendance"><ClipboardCheck size={18} aria-hidden="true"/>Открыть журнал</Link>
      <Link className="button secondary" href="/cabinet/trainings"><CalendarDays size={18} aria-hidden="true"/>Посмотреть расписание</Link>
      <Link className="button secondary" href="/cabinet/bookings"><CalendarCheck2 size={18} aria-hidden="true"/>Посмотреть записи</Link>
      {user.role === "admin" && <Link className="button secondary" href="/cabinet/documents"><FileCheck2 size={18} aria-hidden="true"/>Открыть реестр документов</Link>}
    </div>
    <div className="metric-grid">
      <Metric label="Спортсмены" value={format(value.athletes)} icon={Users}/>
      <Metric label="Тренеры" value={format(value.coaches)} icon={UserRound}/>
      <Metric label="Активные группы" value={format(value.groups)} icon={Layers3}/>
      <Metric label="Посещаемость" value={format(value.attendance,1,"%")} icon={Activity} detail={format(value.marked) + " отметок за 30 дней"}/>
    </div>
    <div className="panel-grid">
      <Card title="Динамика состава" subtitle="Дата зачисления действующих спортсменов · 30 дней">
        <Bars items={value.growth} label={item => dateLabel(item.date)}/>
      </Card>
      <Card title="Загрузка групп" subtitle="Спортсмены по отношению к вместимости">
        <div className="occupancy">{value.occupancy.length ? value.occupancy.map((item,i) => <div key={i}><div><span>{item.name}</span><strong>{item.count} / {item.capacity}</strong></div><progress aria-label={item.name} value={Math.min(item.count,item.capacity)} max={item.capacity}/></div>) : <Empty text="Групп пока нет."/>}</div>
      </Card>
    </div>
    <div className="panel-grid">
      <Card title="Ближайшие тренировки" subtitle="Время московское">
        <div className="border-list">{value.next.length ? value.next.map(item => <div key={item.id}><CalendarDays size={18} aria-hidden="true"/><b>{item.group__name}</b><span>{dateLabel(item.starts_at,true)} · {item.room}</span></div>) : <Empty text="Ближайших тренировок пока нет."/>}</div>
      </Card>
      {value.leads != null && <Card title="Подключение к платформе" subtitle={"Заявки с публичного сайта «" + BRAND + "»"}>
        <Metric label="Новые заявки" value={format(value.leads)} icon={Inbox}/>
        <Link className="button secondary standalone" href="/cabinet/leads">Открыть заявки</Link>
      </Card>}
    </div>
  </>;
}

export default function Cabinet({section: requested}) {
  const router = useRouter();
  const workspace = useRef(null);
  const [session, setSession] = useState(null);
  const [failure, setFailure] = useState("");
  const [leaving, setLeaving] = useState(false);
  const [overlay, setOverlay] = useState("");
  const isClient = session?.user.role === "client";
  const section = isClient && (requested === "overview" || requested === "bookings") ?
    (session.user.club_id ? "bookings" : "my-clubs") : requested;
  useWorkspaceMotion(workspace, section, Boolean(session));

  useEffect(() => {
    let active = true;
    api("session").then(data => {
      if (!active) return;
      if (data.user) setSession(data);
      else router.replace("/login");
    }).catch(error => active && setFailure(error.message));
    return () => {active = false;};
  }, [router]);

  useEffect(() => {
    if (!session) return;
    const shortcut = (event) => {
      if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== "k" || document.querySelector("dialog[open]")) return;
      event.preventDefault();
      setOverlay("search");
    };
    document.addEventListener("keydown",shortcut);
    return () => document.removeEventListener("keydown",shortcut);
  }, [session]);

  if (!session) return <main className="loading-page"><Brand/><h1 className="sr-only">Кабинет</h1><Empty error={failure} text="Загружаем кабинет…"/></main>;
  const user = session.user;
  const item = Object.hasOwn(sections,section) ? sections[section] : null;
  const visible = item && allowed(section,user);
  const close = () => setOverlay("");

  const exit = async () => {
    setLeaving(true);
    try {
      await api("logout","POST");
      window.location.assign("/login");
    } catch (error) {setFailure(error.message);setLeaving(false);close();}
  };

  return <div className="cabinet">
    <a className="skip-link" href="#workspace">К содержанию</a>
    <aside className="sidebar">
      <a className="sidebar-brand" href="/" aria-label={BRAND + " · Главная"}><Brand/></a>
      <div className="club-tile"><span className="club-logo" aria-hidden="true"><Layers3 size={18}/></span><div><strong>{user.club || "Клуб ещё не подключён"}</strong><small>{isClient ? "Клиентский кабинет" : "Кабинет клуба"}</small></div></div>
      <ClubNav user={user} section={section}/>
      <UserNav user={user} exit={exit} leaving={leaving}/>
    </aside>
    <div className="workspace-shell">
      <header className="workspace-toolbar">
        <div className="workspace-crumb"><span>Кабинет</span><span aria-hidden="true">/</span><b>{item?.label || "Раздел"}</b></div>
        <div className="compact-brand"><a href="/" aria-label={BRAND + " · Главная"}><Brand/></a></div>
        <div className="workspace-actions">
          {session.demo && <span className="pill demo-mode">Демо</span>}
          <button className="search-button" type="button" onClick={() => setOverlay("search")} aria-label="Найти раздел" aria-keyshortcuts="Control+K Meta+K">
            <Search size={18} aria-hidden="true"/><span>Найти раздел</span>
          </button>
          <button className="icon-button menu-button" type="button" onClick={() => setOverlay("menu")} aria-label="Открыть меню"><Menu size={23} aria-hidden="true"/></button>
        </div>
      </header>
      <main className="workspace" id="workspace" tabIndex={-1} ref={workspace}>
        <header className="page-head"><h1>{item?.title || "Раздел не найден"}</h1>{item && <p>{section === "bookings" && !isClient ? "Список записавшихся и свободные места по каждой тренировке" : item.description}</p>}</header>
        {failure && <div role="alert" className="notice error">{failure}</div>}
        {!visible ? <Empty error="Раздел недоступен."/> : <>
          {section === "overview" && <Dashboard user={user}/>}
          {["athletes","coaches","groups","trainings"].includes(section) && <Records key={section} resource={section} writable={user.role === "admin"}/>}
          {section === "bookings" && <>{isClient && <div className="toolbar"><span>{user.club}</span><Link className="button secondary" href="/cabinet/my-clubs">Мои клубы</Link></div>}<Bookings client={isClient}/></>}
          {section === "my-clubs" && <ClientClubs configuration={session}/>}
          {section === "client-requests" && <ClubAdmin/>}
          {section === "attendance" && <Journal/>}
          {section === "subscriptions" && <Subscriptions client={isClient}/>}
          {section === "documents" && <Documents demo={session.demo}/>}
          {section === "leads" && <Leads/>}
          {section === "marketing" && <Marketing key={section}/>}
          {section === "integrations" && <Integrations key={section}/>}
          {section === "club-marketing" && <Marketing key={section} club={user.club}/>}
          {section === "club-integrations" && <Integrations key={section} club={user.club}/>}
        </>}
      </main>
    </div>
    {overlay === "search" && <SectionSearch user={user} close={close}/>}
    {overlay === "menu" && <Modal title="Меню кабинета" className="mobile-drawer" close={close}>
      <ClubNav user={user} section={section} onNavigate={close}/><UserNav user={user} exit={exit} leaving={leaving}/>
    </Modal>}
  </div>;
}
