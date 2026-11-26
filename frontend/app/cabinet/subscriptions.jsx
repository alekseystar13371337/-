"use client";

import {useRef, useState} from "react";
import {api, dateLabel, dateValue} from "../../lib/api";
import {Card, Empty, Modal, Table, useData} from "./ui";

const money = new Intl.NumberFormat("ru-RU", {style:"currency",currency:"RUB",maximumFractionDigits:2});
const rubles = minor => money.format(minor/100);
const periods = {active:"Действует",pending:"Ожидает начала",expired:"Истёк"};
const kinds = {payment:"Оплата",refund:"Возврат"};

export function Subscriptions({client}) {
  const [athlete,setAthlete] = useState("");
  const [page,setPage] = useState(1);
  const [dialog,setDialog] = useState(null);
  const [message,setMessage] = useState("");
  const athletes = useData(client ? "" : "athletes");
  const records = useData("subscriptions?page=" + page + (athlete ? "&athlete=" + athlete : ""));
  const close = () => setDialog(null);
  const created = () => {setPage(1);records.reload();setMessage("Абонемент создан.");close();};
  return <>
    {!client && <Card className="filters">
      <label>Спортсмен<select value={athlete} onChange={event => {setAthlete(event.target.value);setPage(1);}}>
        <option value="">Все спортсмены</option>
        {athletes.value?.items.map(item => <option key={item.id} value={item.id}>{item.name} · {item.group__name} · № {item.id}</option>)}
      </select></label>
      <button type="button" className="button primary" disabled={!athletes.value?.items.length} onClick={() => {setMessage("");setDialog("new");}}>Создать абонемент</button>
      {athletes.error && <Empty error={athletes.error} retry={athletes.reload}/>}
    </Card>}
    {message && <p className="notice success" role="status">{message}</p>}
    <Card>
      {!records.value ? <Empty error={records.error} retry={records.reload}/> : records.value.items.length ?
        <Table headers={["Спортсмен и абонемент","Период","Остаток занятий","Оплачено","К оплате",...(client ? [] : ["Операции"])]}>
          {records.value.items.map(item => <tr key={item.id}>
            <td><b>{item.athlete__name}</b><br/>{item.name}</td>
            <td>{dateLabel(item.starts_on)} – {dateLabel(item.ends_on)}<br/><span className={"status " + (item.period === "active" ? "current" : "neutral")}>{periods[item.period]}</span></td>
            <td>{item.remaining} из {item.visit_limit}</td>
            <td>{rubles(item.paid_minor)} из {rubles(item.price_minor)}</td>
            <td><span className={"status " + (item.debt_minor ? "soon" : "current")}>{item.debt_minor ? rubles(item.debt_minor) : "Погашено"}</span></td>
            {!client && <td><button type="button" className="button secondary" onClick={() => setDialog(item)}>Журнал оплат</button></td>}
          </tr>)}
        </Table> : <Empty text="За выбранными спортсменами пока нет абонементов."/>}
      {records.value && (page > 1 || records.value.next) && <div className="actions standalone" aria-label="Страницы абонементов">
        <button type="button" className="button secondary" disabled={page === 1} onClick={() => setPage(page-1)}>Назад</button>
        <span>Страница {page}</span>
        <button type="button" className="button secondary" disabled={!records.value.next} onClick={() => setPage(page+1)}>Далее</button>
      </div>}
    </Card>
    {dialog === "new" && <NewSubscription athletes={athletes.value?.items || []} athlete={athlete} close={close} created={created}/>}
    {dialog && dialog !== "new" && <PaymentJournal subscription={dialog} close={close} reload={records.reload}/>}
  </>;
}

function NewSubscription({athletes,athlete,close,created}) {
  const [error,setError] = useState("");
  const [saving,setSaving] = useState(false);
  async function submit(event) {
    event.preventDefault();
    setError("");setSaving(true);
    const values = Object.fromEntries(new FormData(event.currentTarget));
    try {await api("subscriptions","POST",{...values,visit_limit:Number(values.visit_limit)});created();}
    catch (failure) {setError(failure.message);}
    finally {setSaving(false);}
  }
  return <Modal title="Создать абонемент" close={() => {if (!saving) close();}}>
    <form className="stack" onSubmit={submit}>
      <label>Спортсмен<select name="athlete" defaultValue={athlete} required>
        <option value="">Выберите карточку</option>
        {athletes.map(item => <option key={item.id} value={item.id}>{item.name} · {item.group__name} · № {item.id}</option>)}
      </select></label>
      <label>Название<input name="name" placeholder="Например, 8 групповых тренировок" maxLength={80} required/></label>
      <label>Начало<input name="starts_on" type="date" defaultValue={dateValue()} required/></label>
      <label>Окончание<input name="ends_on" type="date" required/></label>
      <label>Количество занятий<input name="visit_limit" type="number" min="1" max="365" defaultValue="8" required/></label>
      <label>Стоимость, ₽<input name="price" inputMode="decimal" maxLength={9} required/></label>
      {error && <Empty error={error}/>}
      <div className="actions"><button className="button primary" disabled={saving}>{saving ? "Сохраняем…" : "Сохранить"}</button>
        <button type="button" className="button secondary" disabled={saving} onClick={close}>Отмена</button></div>
    </form>
  </Modal>;
}

function PaymentJournal({subscription,close,reload}) {
  const path = "subscriptions/" + subscription.id + "/entries";
  const entries = useData(path);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const [message,setMessage] = useState("");
  const operation = useRef(null);
  async function submit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = Object.fromEntries(new FormData(form));
    operation.current ??= crypto.randomUUID();
    setBusy(true);setError("");setMessage("");
    try {
      await api(path,"POST",{...values,operation:operation.current});
      operation.current = null;form.reset();entries.reload();reload();setMessage("Операция записана.");
    } catch (failure) {setError(failure.message);}
    finally {setBusy(false);}
  }
  return <Modal title="Журнал оплат" close={() => {if (!busy) close();}}>
    <p><b>{subscription.athlete__name}</b> · {subscription.name} · {rubles(subscription.price_minor)}</p>
    <p className="muted">Фиксируйте подтверждённые оплаты и возвраты. Сайт не проводит банковские операции.</p>
    <form className="stack" onSubmit={submit}>
      <label>Тип операции<select name="kind" defaultValue="payment"><option value="payment">Оплата</option><option value="refund">Возврат</option></select></label>
      <label>Сумма, ₽<input name="amount" inputMode="decimal" maxLength={9} required/></label>
      <button className="button primary" disabled={busy}>{busy ? "Сохраняем…" : "Записать операцию"}</button>
    </form>
    {message && <p className="notice success" role="status">{message}</p>}
    {error && <Empty error={error}/>}
    {!entries.value ? <Empty error={entries.error} retry={entries.reload}/> : entries.value.items.length ?
      <Table headers={["Дата","Тип","Сумма"]}>{entries.value.items.map(item => <tr key={item.id}>
        <td>{dateLabel(item.created_at,true)}</td><td>{kinds[item.kind]}</td><td>{rubles(item.amount_minor)}</td>
      </tr>)}</Table> : <Empty text="Операций пока нет."/>}
  </Modal>;
}
