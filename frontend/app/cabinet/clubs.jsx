"use client";

import {useState} from "react";
import {Building2, Check, MapPin} from "lucide-react";
import {ClubPicker} from "../../components/club-picker";
import {api, dateLabel} from "../../lib/api";
import {Card, Empty, Modal, Table, useData} from "./ui";

const applicationStatuses = {pending:"На рассмотрении",rejected:"Отклонена",approved:"Подтверждена"};

export function ClientClubs({configuration}) {
  const clubs = useData("client/clubs");
  const directory = useData(configuration.signup ? "clubs/directory" : null);
  const [showPicker,setShowPicker] = useState(false);
  const [selected,setSelected] = useState(null);
  const [pending,setPending] = useState(false);
  const [error,setError] = useState("");
  const [message,setMessage] = useState("");
  if (!clubs.value) return <Card><Empty error={clubs.error} retry={clubs.reload}/></Card>;
  const {items,applications,active} = clubs.value;
  const blocked = new Set([...items.map(item => item.club_id),...applications.filter(item => item.status === "pending").map(item => item.club_id)]);
  const available = directory.value?.items.filter(item => !blocked.has(item.id));
  const choose = async (action,club,consent) => {
    setPending(true);setError("");setMessage("");
    try {
      await api("client/clubs","POST",{action,club,consent});
      if (action === "switch") {
        window.location.assign("/cabinet/bookings");
        return;
      }
      setShowPicker(false);setSelected(null);
      setMessage("Заявка отправлена. Клуб подтвердит доступ к своим тренировкам.");
      clubs.reload();
    } catch (failure) {setError(failure.message);}
    finally {setPending(false);}
  };
  return <>
    {message && <p className="notice success" role="status">{message}</p>}
    {error && <Empty error={error}/>}
    {items.length > 0 && <div className="panel-grid">
      {items.map(item => <Card key={item.club_id}><div className="booking-head">
        <span className="icon-tile"><Building2 size={21} aria-hidden="true"/></span><div><h2>{item.club__name}</h2><span className="muted">{item.athlete__group__name}</span></div>
        {active === item.club_id && <span className="status current club-active"><Check size={15} aria-hidden="true"/>Активный</span>}
      </div>
      {item.club__city && <p className="club-city"><MapPin size={16} aria-hidden="true"/>{item.club__city}</p>}
      {active === item.club_id ? <a className="button primary standalone" href="/cabinet/bookings">К тренировкам</a> :
        <button type="button" className="button secondary standalone" disabled={pending} onClick={() => choose("switch",item.club_id)}>Выбрать клуб</button>}
      </Card>)}
    </div>}
    {applications.length > 0 && <Card title="Заявки в клубы" subtitle="Когда клуб подтвердит заявку, он появится в списке подключённых клубов.">
      <ul className="club-app-list">{applications.map(item => <li key={item.id}><span>{item.club__name}<small>{item.club__city}</small></span>
        <span className={"status " + (item.status === "pending" ? "soon" : "neutral")}>{applicationStatuses[item.status]}</span></li>)}</ul>
      <button type="button" className="button secondary standalone" onClick={clubs.reload}>Обновить статус</button>
    </Card>}
    {configuration.signup && <Card title="Подключить клуб" subtitle="Найдите клуб, где вы занимаетесь, и подайте заявку.">
      {showPicker ? <form className="stack" onSubmit={event => {
        event.preventDefault();
        choose("apply",selected,new FormData(event.currentTarget).get("consent") === "on");
      }}>
        {available ? <ClubPicker clubs={available} selected={selected} onSelect={setSelected}/> :
          <Empty error={directory.error} retry={directory.reload} text="Загружаем каталог…"/>}
        <label className="checkbox"><input name="consent" type="checkbox" required/><span>Даю <a href={configuration.signup_consent} target="_blank" rel="noreferrer">согласие на обработку данных для подключения к клубу</a>.</span></label>
        <div className="actions"><button className="button primary" disabled={pending || !available?.some(item => item.id === selected)}>Отправить заявку</button>
          <button className="button secondary" type="button" disabled={pending} onClick={() => {setShowPicker(false);setSelected(null);}}>Отмена</button></div>
      </form> : <button type="button" className="button primary" onClick={() => {setShowPicker(true);directory.reload();}}>Добавить клуб</button>}
    </Card>}
    {!items.length && !applications.length && !configuration.signup && <Card><Empty text="Клубы ещё не подключены. Попросите администратора клуба выдать приглашение."/></Card>}
  </>;
}

export function ClubAdmin() {
  const requests = useData("club/applications");
  const athletes = useData("athletes");
  const [selected,setSelected] = useState(null);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const [message,setMessage] = useState("");
  if (!requests.value) return <Card><Empty error={requests.error} retry={requests.reload}/></Card>;
  const {items,city,enabled,signup} = requests.value;
  async function mutate(route,data,text) {
    setBusy(true);setError("");setMessage("");
    try {await api(route,"PATCH",data);setSelected(null);setMessage(text);requests.reload();}
    catch (error) {setError(error.message);}
    finally {setBusy(false);}
  }
  return <>
    {message && <p className="notice success" role="status">{message}</p>}
    {!selected && error && <Empty error={error}/>}
    <Card title="Регистрация через каталог" subtitle="Показывает название клуба и город на странице регистрации. Запись на тренировки открывается после подтверждения заявки.">
      {signup ? <form className="stack" onSubmit={event => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        mutate("club/applications",{city:form.get("city"),enabled:form.get("enabled") === "on"},"Настройки каталога сохранены.");
      }}>
        <label>Город<input name="city" defaultValue={city} maxLength={100}/></label>
        <label className="checkbox"><input name="enabled" type="checkbox" defaultChecked={enabled}/>Показывать клуб в каталоге</label>
        <button className="button primary" disabled={busy}>Сохранить настройки</button>
      </form> : <p className="notice">Самостоятельная регистрация отключена в настройках сайта.</p>}
    </Card>
    <Card title="Заявки от клиентов" subtitle="Перед подтверждением сверьте клиента с карточкой спортсмена.">
      <div className="toolbar"><button className="button secondary" onClick={requests.reload}>Обновить</button></div>
      {items.length ? <Table headers={["Имя","Логин","Дата","Статус",""]}>{items.map(item => <tr key={item.id}>
        <td>{item.profile__user__first_name}</td><td>{item.profile__user__username}</td><td>{dateLabel(item.submitted_at,true)}</td>
        <td><span className={"status " + (item.status === "pending" ? "soon" : "neutral")}>{applicationStatuses[item.status]}</span></td>
        <td>{item.status === "pending" && <button type="button" className="button secondary" onClick={() => {setError("");setSelected(item);}}>Рассмотреть</button>}</td>
      </tr>)}</Table> : <Empty text="Заявок пока нет."/>}
    </Card>
    {selected && <Modal title="Подключить клиента" close={() => {if (!busy) {setSelected(null);setError("");}}}>
      <p>{selected.profile__user__first_name} · {selected.profile__user__username}</p>
      <form className="stack" onSubmit={event => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        mutate("club/applications/"+selected.id,{action:"approve",athlete:form.get("athlete"),verified:form.get("verified") === "on"},"Клиент подключён.");
      }}>
        <label>Карточка спортсмена<select name="athlete" aria-label="Карточка спортсмена" required>
          <option value="">Выберите спортсмена</option>{athletes.value?.items.map(item => <option key={item.id} value={item.id}>{item.name} · {item.group__name} · № {item.id}</option>)}
        </select></label>
        <label className="checkbox"><input name="verified" type="checkbox" required/>Сверил номер карточки и подтвердил право заявителя на доступ</label>
        {(error || athletes.error) && <Empty error={error || athletes.error}/>}
        <div className="actions"><button className="button primary" disabled={busy || !athletes.value}>Подтвердить</button>
          <button type="button" className="button secondary" disabled={busy} onClick={() => mutate("club/applications/"+selected.id,{action:"reject"},"Заявка отклонена.")}>Отклонить</button>
        </div>
      </form>
    </Modal>}
  </>;
}
