"use client";

import {useState} from "react";
import Link from "next/link";
import {Info, RefreshCw, Settings2} from "lucide-react";
import {BRAND} from "../../components/brand";
import {api, dateLabel, dateValue, format} from "../../lib/api";
import {Bars, Card, Empty, Metric, Table, useData} from "./ui";

const webKpis = [
  ["users","Уникальные посетители",0],["visits","Визиты",0],["pageviews","Просмотры",0],["avgVisitDurationSeconds","Средний визит",0," сек."],
  ["bounceRate","Отказы",1,"%"],["pageDepth","Глубина просмотра",2],["conversions","Целевые визиты",0],["conversionRate","Конверсия визитов",2,"%"],
];
const adKpis = [
  ["cost","Расходы",2],["daily_budget","Дневные бюджеты",2],["impressions","Показы",0],["clicks","Клики",0],
  ["ctr","CTR",2,"%"],["cpc","CPC",2],["cpm","CPM",2],["leads","Конверсии цели",2],["cpa","CPA",2],
  ["cr","Конверсия кликов",2,"%"],["cac","CAC канала",2],["roas","ROAS",1,"%"],["romi","ROMI",1,"%"],
];
const stages = {visit:"Посещение главной",cta:"Нажатие «Подключить клуб»",lead:"Заявка принята"};
const presets = [["1","Сегодня"],["7","7 дней"],["30","30 дней"],["custom","Свой период"]];

function dates(days) {
  const now = new Date();
  return {start:dateValue(new Date(now.getTime() - 86400000 * (days - 1))),end:dateValue(now)};
}

function Breakdown({title,subtitle,items}) {
  const max = Math.max(...(items || []).map(row => row.count),1);
  return <Card title={title} subtitle={subtitle}><div className="occupancy breakdown">{items?.length ? items.map((row,i) =>
    <div key={i}><div><span>{row.name}</span><b>{format(row.count)}</b></div><progress value={row.count} max={max}/></div>
  ) : <Empty text="За выбранный период нет данных."/>}</div></Card>;
}

function Metrika({data}) {
  if (!data) return <Card title="Яндекс Метрика"><Empty text="Для этого периода ещё нет отчёта. Нажмите «Обновить»."/></Card>;
  return <>
    <div className="metric-grid">{webKpis.map(([key,label,digits,suffix]) => <Metric key={key} label={label} value={format(data.kpis[key],digits,suffix)}/>)}</div>
    {data.sampled && <p className="notice">Метрика сформировала часть отчётов по выборке.</p>}
    <Card title="Динамика визитов" subtitle="По дням за выбранный период"><Bars items={data.timeline} label={item => dateLabel(item.date)}/></Card>
    <div className="panel-grid">
      <Breakdown title="Источники трафика" subtitle="По визитам" items={data.sources}/>
      <Breakdown title="География" subtitle="Города по визитам" items={data.geo}/>
      <Breakdown title="Устройства" subtitle="По визитам" items={data.devices}/>
      <Breakdown title="Популярные страницы" subtitle="Просмотры публичных страниц" items={data.pages}/>
    </div>
  </>;
}

function Direct({data,demo}) {
  if (!data) return <Card title="Яндекс Директ"><Empty text="Для этого периода ещё нет отчёта. Нажмите «Обновить»."/></Card>;
  const amount = (key,n,suffix) => suffix || (["cost","daily_budget","cpc","cpm","cpa","cac"].includes(key) && demo ? " ₽" : "");
  return <>
    <div className="metric-grid">{adKpis.map(([key,label,precision,suffix]) => <Metric key={key} label={label} value={format(data.totals[key],precision,amount(key,data.totals[key],suffix))}/>)}</div>
    <p className="muted">{demo ? "Расходы и доходы для расчётов смоделированы." : "Суммы в валюте аккаунта. Расходы показаны с НДС. CPA относится к выбранной цели. Для CAC нужны новые плательщики, для ROAS нужны продажи канала за вычетом возвратов, для ROMI также нужны прямые затраты. Без этих данных показатели недоступны."}</p>
    <div className="panel-grid">
      <Card title="Динамика расходов"><Bars items={data.timeline} label={item => dateLabel(item.date)} value={item => item.cost} digits={2}/></Card>
      <Card title="Динамика кликов"><Bars items={data.timeline} label={item => dateLabel(item.date)} value={item => item.clicks} color="teal"/></Card>
    </div>
    <Card title="Кампании" subtitle="Дневной бюджет показан на момент синхронизации. Расходы относятся к выбранным датам.">
      {data.campaigns.length ? <Table headers={["Кампания",...adKpis.map(item => item[1])]}>{data.campaigns.map(item => <tr key={item.id}><td>{item.name}</td>
        {adKpis.map(([key,,precision,suffix]) => <td key={key}>{format(item[key],precision,amount(key,item[key],suffix))}</td>)}
      </tr>)}</Table> : <Empty text="Кампаний за период нет."/>}
    </Card>
  </>;
}

function Funnel({data}) {
  const base = data.steps[0]?.visits || 0;
  return <Card title="Воронка подключения" subtitle={"Действия в одном сеансе с разрешённой аналитикой · " + BRAND}>
    <div className="occupancy">{data.steps.map(item => <div key={item.event}><div><span>{stages[item.event]}</span><b>{format(item.visits)}{base > 0 && " · " + format(100 * item.visits / base,1,"%")}</b></div><progress max={base || 1} value={item.visits}/></div>)}</div>
    <p className="muted">Успешные входы в кабинет за период, вне воронки подключения: {format(data.logins)}.</p>
  </Card>;
}

export function Marketing({club}) {
  const [preset,setPreset] = useState("30");
  const [draft,setDraft] = useState(() => dates(30));
  const [period,setPeriod] = useState(() => dates(30));
  const [selectedTab,setTab] = useState(null);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const [fresh,setFresh] = useState(null);
  const endpoint = club ? "club/marketing" : "marketing";
  const settingsPath = club ? "/cabinet/club-integrations" : "/cabinet/integrations";
  const report = useData(endpoint + "?" + new URLSearchParams(period).toString());
  const data = fresh?.start === period.start && fresh?.end === period.end ? fresh : report.value;
  const directOnly = data?.mode === "LIVE" && data.integration.direct_connected &&
    (!data.integration.metrika_connected || !data.integration.counter_id);
  const tab = selectedTab ?? (directOnly ? "direct" : "metrika");
  const choose = (key) => {
    setPreset(key);
    setError("");
    if (key === "custom") return;
    const selected = dates(Number(key));setPeriod(selected);setDraft(selected);setFresh(null);
  };
  const sync = async () => {
    setBusy(true);setError("");
    try {const result = await api(endpoint,"POST",period);setFresh(result);}
    catch (err) {setError(err.message);} finally {setBusy(false);}
  };
  return <>
    {club && <p className="notice"><Info size={19} aria-hidden="true"/>{club} · отчёты по собственным подключениям Яндекса</p>}
    <Card>
      <div className="toolbar analytics-tools"><div className="segmented" aria-label="Период">
        {presets.map(([id,label]) => <button type="button" className={preset === id ? "selected" : ""} aria-pressed={preset === id} key={id} disabled={busy} onClick={() => choose(id)}>{label}</button>)}
      </div><div className="actions">
        {data && <span className={"pill " + (data.mode === "DEMO" ? "demo-pill" : "live-pill")}>{data.mode === "DEMO" ? "DEMO · Синтетическая статистика Яндекса" : "LIVE · Яндекс"}</span>}
        <button type="button" disabled={busy} className="button secondary" onClick={sync}><RefreshCw size={16} aria-hidden="true"/>{busy ? "Обновляем…" : "Обновить"}</button>
      </div></div>
      {data && <p className="panel-subtitle report-period">Отчётный период {dateLabel(data.start)} – {dateLabel(data.end)}</p>}
      {preset === "custom" && <form className="filters inline-form" onSubmit={e => {e.preventDefault();setFresh(null);setPeriod(draft);setError("");}}>
        <label>Начало<input value={draft.start} type="date" required max={draft.end} onChange={e => setDraft({...draft,start:e.target.value})}/></label>
        <label>Окончание<input value={draft.end} type="date" required min={draft.start} max={dateValue()} onChange={e => setDraft({...draft,end:e.target.value})}/></label>
        <button className="button primary" disabled={busy}>Применить</button>
      </form>}
    </Card>
    <div className="tabs" aria-label="Источники аналитики">{[["metrika","Яндекс Метрика"],["direct","Яндекс Директ"],...(!club ? [["funnel","Воронка"]] : [])].map(([id,label]) =>
      <button type="button" className={id === tab ? "active" : ""} aria-pressed={id === tab} key={id} onClick={() => setTab(id)}>{label}</button>)}</div>
    {(error || report.error || data?.errors?.[tab]) && <Empty error={error || report.error || data.errors[tab]} retry={report.error ? report.reload : undefined}/>}
    {!data ? !(error || report.error) && <Empty text="Загружаем аналитику…"/> : <>
      {tab === "metrika" && (data.mode === "LIVE" && (!data.integration.metrika_connected || !data.integration.counter_id) ?
        <Card title="Яндекс Метрика"><Empty text="Подключите счётчик и токен Метрики в настройках интеграций."/></Card> : <Metrika data={data.metrika}/>)}
      {tab === "direct" && (data.mode === "LIVE" && !data.integration.direct_connected ?
        <Card title="Яндекс Директ"><Empty text="Подключите рекламный аккаунт Директа в настройках интеграций."/></Card> : <Direct data={data.direct} demo={data.mode === "DEMO"}/>)}
      {tab === "funnel" && data.funnel && <Funnel data={data.funnel}/>}
    </>}
    <Link className="button secondary standalone" href={settingsPath}><Settings2 size={17}/>Настройки интеграций</Link>
  </>;
}

export function Integrations({club}) {
  const endpoint = club ? "club/integrations" : "integrations";
  const {value,error,reload} = useData(endpoint);
  return value ? <IntegrationForm initial={value} endpoint={endpoint} club={club}/> : <Empty error={error} retry={reload}/>;
}

function IntegrationForm({initial,endpoint,club}) {
  const [config,setConfig] = useState(initial);
  const [mode,setMode] = useState(initial.mode);
  const [message,setMessage] = useState("");
  const [failure,setFailure] = useState("");
  const [busy,setBusy] = useState("");
  const submit = async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    setBusy("save");setFailure("");setMessage("");
    try {
      setConfig(await api(endpoint,"POST",{...data,clear_metrika:data.clear_metrika === "on",clear_direct:data.clear_direct === "on"}));
      for (const source of ["metrika","direct"]) {
        form.elements[source + "_token"].value = "";
        form.elements["clear_" + source].checked = false;
      }
      setMessage("Настройки сохранены.");
    } catch (err) {setFailure(err.message);}
    finally {setBusy("");}
  };
  const verify = async (source) => {
    setBusy(source);setFailure("");setMessage("");
    try {
      const result = await api(endpoint + "/check","POST",{source});
      setConfig(prior => ({...prior,[source + "_status"]:result.status}));
    } catch (err) {setFailure(err.message);}
    finally {setBusy("");}
  };
  return <form onSubmit={submit} className="stack settings-form" autoComplete="off">
    <div className="notice integration-banner"><Info size={19} aria-hidden="true"/><span>{club ? club + ". " : ""}Метрику и Директ можно подключать независимо. Сохраните настройки перед проверкой соединения.</span></div>
    <Card title="Режим отчётов">
      <label>Источник статистики<select name="mode" value={mode} onChange={e => setMode(e.target.value)}>
        <option value="DEMO">DEMO · синтетические данные</option><option value="LIVE">LIVE · отчёты Яндекса</option>
      </select></label>
    </Card>
    <div className="panel-grid settings-panels">
      <Card title="Яндекс Метрика">
        <label>ID счётчика<input name="counter_id" inputMode="numeric" pattern="[0-9]*" maxLength="16" defaultValue={initial.counter_id}/></label>
        <label>ID цели {club ? "клуба" : "успешной заявки"}<input name="metrika_goal" inputMode="numeric" pattern="[0-9]*" maxLength="16" defaultValue={initial.metrika_goal}/></label>
        <label>OAuth-токен Метрики<input name="metrika_token" type="password" maxLength="2048" autoComplete="new-password" placeholder={config.metrika_connected ? "Задан на сервере" : "Введите токен"}/></label>
        <label className="checkbox"><input name="clear_metrika" type="checkbox"/>Удалить токен, сохранённый в кабинете</label>
        <ServiceStatus source="metrika" config={config} busy={busy} verify={verify}/>
      </Card>
      <Card title="Яндекс Директ">
        <label>Логин клиента<input name="direct_login" maxLength="64" defaultValue={initial.direct_login} placeholder="Для доступа от агентства"/></label>
        <label>OAuth-токен Директа<input name="direct_token" type="password" maxLength="2048" autoComplete="new-password" placeholder={config.direct_connected ? "Задан на сервере" : "Введите токен"}/></label>
        <label className="checkbox"><input name="clear_direct" type="checkbox"/>Удалить токен, сохранённый в кабинете</label>
        <ServiceStatus source="direct" config={config} busy={busy} verify={verify}/>
      </Card>
    </div>
    {failure && <Empty error={failure}/>}
    {message && <p className="notice success" role="status">{message}</p>}
    <div className="actions"><button className="button primary" disabled={Boolean(busy)}>{busy === "save" ? "Сохраняем…" : "Сохранить настройки"}</button><Link className="button secondary" href={club ? "/cabinet/club-marketing" : "/cabinet/marketing"}>Открыть аналитику</Link></div>
  </form>;
}

function ServiceStatus({source,config,busy,verify}) {
  const status = config[source+"_status"];
  const style = status === "Данные получены" || status === "Соединение подтверждено" ? "current" :
    status === "Подключение не проверено" ? "neutral" : "soon";
  return <div className="service-status">
    <p role="status"><span className={"status " + style}>{status}</span></p>
    <small>Последняя синхронизация · {dateLabel(config[source+"_synced_at"],true)}</small>
    <button className="button secondary" type="button" disabled={Boolean(busy)} onClick={() => verify(source)}>{busy === source ? "Проверяем…" : "Проверить соединение"}</button>
  </div>;
}
