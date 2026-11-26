"use client";

import {useState} from "react";
import {CalendarCheck2, Clock3, MapPin, RefreshCw, UserRound} from "lucide-react";
import {api, dateLabel} from "../../lib/api";
import {Card, Empty, Modal, Table, useData} from "./ui";

export function Bookings({client}) {
  const schedule = useData("bookings");
  if (!schedule.value) return <Card><Empty error={schedule.error} retry={schedule.reload}/></Card>;
  return client ? <ClientSchedule schedule={schedule}/> : <StaffSchedule schedule={schedule}/>;
}

function ClientSchedule({schedule}) {
  const [selected,setSelected] = useState("");
  const [saving,setSaving] = useState(false);
  const chosen = useData(selected ? "bookings?athlete=" + selected : "");
  const source = selected ? chosen : schedule;
  return <>
    {schedule.value.athletes?.length > 1 && <Card className="filters">
      <label>Спортсмен<select value={selected || String(schedule.value.athlete)} disabled={saving} onChange={event => setSelected(event.target.value)}>
        {schedule.value.athletes.map(athlete => <option key={athlete.id} value={athlete.id}>{athlete.name} · {athlete.group__name}</option>)}
      </select></label>
    </Card>}
    {source.value ? <ClientBookingList key={source.value.athlete} schedule={source} setSaving={setSaving}/> :
      <Card><Empty error={source.error} retry={() => {if (source.error) setSelected("");schedule.reload();}}/></Card>}
  </>;
}

function ClientBookingList({schedule,setSaving}) {
  const [onlyMine,setOnlyMine] = useState(false);
  const [pending,setPending] = useState(null);
  const [notice,setNotice] = useState(null);
  const items = schedule.value.items;
  const shown = onlyMine ? items.filter(item => item.booked) : items;
  const change = async item => {
    setPending(item.id);setSaving(true);setNotice(null);
    try {
      await api("bookings/" + item.id + "?athlete=" + schedule.value.athlete,item.booked ? "DELETE" : "POST");
      setNotice({text:item.booked ? "Запись отменена." : "Вы записаны на тренировку.",error:false});
    } catch (error) {setNotice({text:error.message,error:true});}
    finally {schedule.reload();setPending(null);setSaving(false);}
  };

  return <>
    <div className="toolbar"><div className="segmented" aria-label="Фильтр тренировок">
      <button type="button" className={!onlyMine ? "selected" : ""} aria-pressed={!onlyMine} onClick={() => setOnlyMine(false)}>Все тренировки</button>
      <button type="button" className={onlyMine ? "selected" : ""} aria-pressed={onlyMine} onClick={() => setOnlyMine(true)}>Мои записи · {items.filter(item => item.booked).length}</button>
    </div><div className="actions"><span>Время московское</span>
      <button type="button" className="button secondary" disabled={pending !== null} onClick={schedule.reload}><RefreshCw size={16} aria-hidden="true"/>Обновить</button>
    </div></div>
    {notice && <div role={notice.error ? "alert" : "status"} className={"notice " + (notice.error ? "error" : "success")}>{notice.text}</div>}
    {shown.length ? <div className="panel-grid booking-grid">
      {shown.map(item => <Card key={item.id}>
        <div className="booking-head"><span className="icon-tile"><CalendarCheck2 size={21} aria-hidden="true"/></span><div><h2>{item.group}</h2><b>{dateLabel(item.starts_at,true)}</b></div></div>
        <div className="booking-details">
          <span><Clock3 size={16} aria-hidden="true"/>{item.duration} мин.</span>
          <span><MapPin size={16} aria-hidden="true"/>{item.room}</span>
          <span><UserRound size={16} aria-hidden="true"/>{item.coach}</span>
        </div>
        <div className="booking-footer">
          <span className={"status " + (item.booked ? "current" : item.available ? "neutral" : "soon")}>
            {item.booked ? "Вы записаны" : item.available ? "Свободных мест: " + item.available : "Мест нет"}
          </span>
          <button type="button" className={"button " + (item.booked ? "secondary" : "primary")}
            disabled={pending !== null || (!item.booked && !item.available) || item.started} onClick={() => change(item)}>
            {pending === item.id ? "Сохраняем…" : item.booked ? "Отменить запись" : "Записаться"}
          </button>
        </div>
      </Card>)}
    </div> : <Card><Empty text={onlyMine ? "У вас пока нет записей на предстоящие тренировки." : "В расписании вашей группы пока нет предстоящих тренировок."}/></Card>}
  </>;
}

function StaffSchedule({schedule}) {
  const [selection,setSelection] = useState("");
  const [history,setHistory] = useState(false);
  const items = schedule.value.items;
  const shown = items.filter(item => item.started === history);
  const selected = shown.find(item => String(item.id) === selection);
  return <>
    <Card className="filters">
      <label>Период<select value={history ? "history" : "upcoming"} aria-label="Период" onChange={event => {setHistory(event.target.value === "history");setSelection("");}}>
        <option value="upcoming">Предстоящие</option><option value="history">Прошедшие за 7 дней</option>
      </select></label>
      <label>Тренировка<select aria-label="Тренировка" value={selection} onChange={event => setSelection(event.target.value)}>
        <option value="">{shown.length ? "Выберите тренировку…" : "Нет тренировок за период"}</option>
        {shown.map(item => <option value={item.id} key={item.id}>{dateLabel(item.starts_at,true)} · {item.group} · {item.booked_count} из {item.capacity}</option>)}
      </select></label>
      {!selected && <button type="button" className="button secondary" onClick={schedule.reload}><RefreshCw size={16} aria-hidden="true"/>Обновить</button>}
    </Card>
    {selected ? <Participants key={selected.id} training={selected} reloadSchedule={schedule.reload}/> :
      <Card><Empty text="Выберите тренировку, чтобы увидеть список записавшихся."/></Card>}
  </>;
}

function Participants({training,reloadSchedule}) {
  const {value,error,reload} = useData("bookings/" + training.id + "/participants");
  const [selected,setSelected] = useState(null);
  const [failure,setFailure] = useState("");
  const [pending,setPending] = useState(false);
  const cancel = async () => {
    setPending(true);setFailure("");
    try {
      await api("bookings/" + training.id + "/participants/" + selected.athlete_id,"DELETE");
      setSelected(null);reload();reloadSchedule();
    } catch (error) {setFailure(error.message);reload();reloadSchedule();}
    finally {setPending(false);}
  };
  return <Card title={training.group} subtitle={dateLabel(training.starts_at,true) + " · " + training.room + " · Записано " + training.booked_count + " из " + training.capacity}>
    <div className="toolbar"><button type="button" className="button secondary" disabled={pending} onClick={() => {reload();reloadSchedule();}}><RefreshCw size={16} aria-hidden="true"/>Обновить список</button></div>
    {!value ? <Empty error={error} retry={reload}/> : value.items.length ? <Table headers={["Спортсмен",...(value.started ? [] : [""])]}>
      {value.items.map(item => <tr key={item.athlete_id}><td>{item.athlete__name}</td>
        {!value.started && <td><button className="button secondary" type="button" onClick={() => {setFailure("");setSelected(item);}}>Снять запись</button></td>}
      </tr>)}
    </Table> : <Empty text="На тренировку пока никто не записался."/>}
    {selected && <Modal title="Снять запись" close={() => setSelected(null)}>
      <p>Отменить запись для спортсмена «{selected.athlete__name}»?</p>
      {failure && <Empty error={failure}/>}
      <div className="actions"><button className="button secondary" type="button" disabled={pending} onClick={() => setSelected(null)}>Назад</button><button className="button danger" type="button" disabled={pending} onClick={cancel}>Снять запись</button></div>
    </Modal>}
  </Card>;
}

export function ClientAccess({athlete,close}) {
  const {value,error,reload} = useData("athletes/" + athlete.id + "/client-access");
  const [url,setUrl] = useState("");
  const [expires,setExpires] = useState(null);
  const [pending,setPending] = useState(false);
  const [notice,setNotice] = useState("");
  const [failure,setFailure] = useState("");
  const change = async method => {
    setPending(true);setFailure("");setNotice("");
    try {
      const result = await api("athletes/" + athlete.id + "/client-access",method);
      if (method === "POST") {
        setUrl(window.location.origin + "/activate#" + result.token);
        setExpires(result.expires_at);
      } else {
        setUrl("");setExpires(null);setNotice("Клиентский доступ отключён.");
      }
      reload();
    } catch (error) {setFailure(error.message);reload();}
    finally {setPending(false);}
  };
  return <Modal title="Доступ клиента" close={close}>
    <p>{athlete.name}</p>
    {!value ? <Empty error={error} retry={reload}/> : value.active ?
      <p>Кабинет активирован. Клиент может записываться на тренировки своей группы.</p> :
      <p>{value.expires_at ? "Приглашение действует до " + dateLabel(value.expires_at,true) + " МСК." :
        "Создайте одноразовую ссылку для этой карточки. Родитель может открыть её в своём клиентском аккаунте."}</p>}
    {url && <div className="stack"><label>Ссылка для клиента<input readOnly value={url} onFocus={event => event.currentTarget.select()}/></label>
      <p className="muted">Передайте ссылку клиенту. Она действует до {dateLabel(expires,true)} МСК.</p>
      <button type="button" className="button secondary" onClick={async () => {
        try {await navigator.clipboard.writeText(url);setNotice("Ссылка скопирована.");}
        catch {setNotice("Выделите ссылку в поле и скопируйте её вручную.");}
      }}>Скопировать ссылку</button>
    </div>}
    {notice && <p className="notice success" role="status">{notice}</p>}
    {failure && <Empty error={failure}/>}
    {value && <div className="actions standalone">
      {!value.active && <button type="button" className="button primary" disabled={pending} onClick={() => change("POST")}>{value.expires_at || url ? "Выдать новую ссылку" : "Создать приглашение"}</button>}
      {(value.active || value.expires_at) && <button type="button" className="button secondary" disabled={pending} onClick={() => change("DELETE")}>{value.active ? "Отключить доступ" : "Отозвать приглашение"}</button>}
    </div>}
  </Modal>;
}
