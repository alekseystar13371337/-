"use client";

import {useState} from "react";
import {Download, FileLock2, KeyRound, Pencil, Plus, Search, Trash2} from "lucide-react";
import {api, dateLabel, dateValue, timeValue} from "../../lib/api";
import {Card, Empty, Modal, Table, useData} from "./ui";
import {ClientAccess} from "./bookings";

const schemas = {
  athletes: { headers:["Спортсмен","Группа","Дата зачисления"], fields:[["name","ФИО"],["group","Группа","select","groups"],["joined_on","Дата зачисления","date"]],
    row:(item) => [item.name,item.group__name,dateLabel(item.joined_on)], singular:"спортсмена"},
  coaches: { headers:["Тренер","Специализация"], fields:[["name","ФИО"],["specialty","Специализация"]],
    row:(item) => [item.name,item.specialty], singular:"тренера"},
  groups: {headers:["Название группы","Тренер","Вместимость"], fields:[["name","Название"],["coach","Тренер","select","coaches"],["capacity","Вместимость","number"]],
    row:(item) => [item.name,item.coach__name,item.capacity], singular:"группу"},
  trainings: {headers:["Группа","Начало (МСК)","Длительность","Зал"], fields:[["group","Группа","select","groups"],["starts_at","Начало (МСК)","datetime-local"],["duration","Длительность, мин.","number"],["room","Зал"]],
    row:(item) => [item.group__name,dateLabel(item.starts_at,true),item.duration + " мин.",item.room], singular:"тренировку"},
};

const filtersByResource = {athletes:["group__name","Группа"],groups:["coach__name","Тренер"],trainings:["group__name","Группа"]};

function comparable(value) {
  return String(value ?? "").toLocaleLowerCase("ru").replaceAll("ё","е").trim();
}

function matches(query, fields) {
  const text = comparable(fields.join(" "));
  return comparable(query).split(/\s+/).every(word => text.includes(word));
}

function ListControls({query, setQuery, placeholder, children, clear}) {
  return <div className="list-controls">
    <label className="search-field"><Search size={18} aria-hidden="true"/><span className="sr-only">{placeholder}</span>
      <input type="search" placeholder={placeholder} value={query} onChange={event => setQuery(event.target.value)}/>
    </label>
    {children}
    {clear && <button className="button secondary" type="button" onClick={clear}>Сбросить фильтры</button>}
  </div>;
}

function FilterSelect({label, value, change, items, all}) {
  return <label className="filter-select"><span>{label}</span><select aria-label={label} value={value} onChange={event => change(event.target.value)}>
    <option value="">{all}</option>{items.map(([id,name]) => <option key={id} value={id}>{name}</option>)}
  </select></label>;
}

function DeleteModal({selected, close, remove, failure, busy}) {
  return <Modal title="Удаление записи" close={close}><p>Удалить «{selected}»?</p>
    {failure && <Empty error={failure}/>}
    <div className="actions"><button className="button secondary" onClick={close}>Отмена</button><button className="button danger" onClick={remove} disabled={busy}>Удалить</button></div>
  </Modal>;
}

export function Records({resource, writable}) {
  const {value, error, reload} = useData(resource);
  const schema = schemas[resource];
  const dependency = schema.fields.find(field => field[3])?.[3];
  const options = useData(writable ? dependency : null);
  const [modal,setModal] = useState(null);
  const [clientAccess,setClientAccess] = useState(null);
  const [remove,setRemove] = useState(null);
  const [failure,setFailure] = useState("");
  const [message,setMessage] = useState("");
  const [busy,setBusy] = useState(false);
  const [query,setQuery] = useState("");
  const [filter,setFilter] = useState("");
  const filterConfig = filtersByResource[resource];
  const items = value?.items || [];
  const filterItems = filterConfig ? [...new Set(items.map(item => item[filterConfig[0]]).filter(Boolean))].sort((a,b) => a.localeCompare(b,"ru")) : [];
  const shown = items.filter(item => (!filter || item[filterConfig[0]] === filter) && matches(query, schema.row(item)));
  const open = (state, type) => {setFailure(""); type === "delete" ? setRemove(state) : setModal(state);};
  const action = async (method,item,data) => {
    setBusy(true);setFailure("");setMessage("");
    try {
      await api(resource + (item?.id ? "/" + item.id : ""),method,data);
      setModal(null);setRemove(null);
      setMessage(method === "DELETE" ? "Запись удалена." : "Запись сохранена.");
      reload();
    } catch (err) {setFailure(err.message);}
    finally {setBusy(false);}
  };
  return <Card>
    <div className="toolbar"><span className="list-count" aria-live="polite">{value ? `Записей: ${shown.length} из ${items.length}` : ""}</span>{writable && <button className="button primary" type="button" onClick={() => open({})}><Plus size={17}/>Добавить {schema.singular}</button>}</div>
    {items.length > 0 && <ListControls query={query} setQuery={setQuery} placeholder="Поиск по записям" clear={query || filter ? () => {setQuery("");setFilter("");} : null}>
      {filterConfig && <FilterSelect label={filterConfig[1]} value={filter} change={setFilter} items={filterItems.map(name => [name,name])} all="Все"/>}
    </ListControls>}
    {message && <p className="notice success" role="status">{message}</p>}
    {!value ? <Empty error={error} retry={reload}/> : shown.length ? <Table headers={[...schema.headers,...(writable ? [""] : [])]}>
      {shown.map(item => <tr key={item.id}>{schema.row(item).map((cell,i) => <td key={i}>{cell}</td>)}{writable && <td><div className="row-actions">
        {resource === "athletes" && <button className="icon-button" type="button" aria-label={"Доступ клиента: " + item.name} title="Доступ клиента" onClick={() => setClientAccess(item)}><KeyRound size={17}/></button>}
        <button className="icon-button" aria-label={"Изменить: " + schema.row(item)[0]} title="Изменить" onClick={() => open(item)}><Pencil size={17}/></button>
        <button className="icon-button destructive" aria-label={"Удалить: " + schema.row(item)[0]} title="Удалить" onClick={() => open(item,"delete")}><Trash2 size={17}/></button>
      </div></td>}</tr>)}
    </Table> : <Empty text={items.length ? "Ничего не найдено. Измените запрос или сбросьте фильтры." : "Записей пока нет."}/>}
    {modal && <Modal title={modal.id ? "Редактирование записи" : "Добавление записи"} close={() => setModal(null)}>
      <form className="stack" onSubmit={e => {
        e.preventDefault();
        const values = Object.fromEntries(new FormData(e.currentTarget));
        if (values.starts_at) values.starts_at += ":00+03:00";
        action(modal.id ? "PATCH" : "POST",modal,values);
      }}>
        {schema.fields.map(([id,label,type],index) => <label key={id}>{label}{type === "select" ?
          <select name={id} aria-label={label} required defaultValue={modal[id + "_id"] ?? ""}><option value="">Выберите…</option>{options.value?.items.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select> :
          <input name={id} data-dialog-focus={index === 0 ? true : undefined} required type={type || "text"} maxLength="120" min={type === "number" ? "1" : undefined}
            defaultValue={type === "datetime-local" && modal[id] ? timeValue(modal[id]) : modal[id] ?? (id === "joined_on" ? dateValue() : "")}/>}
        </label>)}
        {(failure || options.error) && <Empty error={failure || options.error}/>}
        <button className="button primary" disabled={busy}>{busy ? "Сохраняем…" : "Сохранить"}</button>
      </form>
    </Modal>}
    {remove && <DeleteModal selected={schema.row(remove)[0]} busy={busy} failure={failure} close={() => setRemove(null)} remove={() => action("DELETE",remove)}/>}
    {clientAccess && <ClientAccess athlete={clientAccess} close={() => setClientAccess(null)}/>}
  </Card>;
}

export function Journal() {
  const trainings = useData("trainings");
  const [choice,setChoice] = useState("");
  const [group,setGroup] = useState("");
  const [period,setPeriod] = useState("past");
  const rows = trainings.value?.items || [];
  const groupOptions = [...new Set(rows.map(item => item.group__name))].sort((a,b) => a.localeCompare(b,"ru"));
  const now = Date.now();
  const shown = rows.filter(item => (!group || item.group__name === group) &&
    (!period || (period === "past" ? Date.parse(item.starts_at) <= now : Date.parse(item.starts_at) > now)));
  return <>
    <Card className="filters">
      <FilterSelect label="Группа" value={group} change={value => {setGroup(value);setChoice("");}} items={groupOptions.map(name => [name,name])} all="Все группы"/>
      <FilterSelect label="Период" value={period} change={value => {setPeriod(value);setChoice("");}} items={[["past","Прошедшие"],["future","Предстоящие"]]} all="Все занятия"/>
      <label>Тренировка<select aria-label="Тренировка" value={choice} onChange={event => setChoice(event.target.value)}>
        <option value="">{shown.length ? "Выберите тренировку…" : "Нет занятий за период"}</option>{shown.map(item => <option key={item.id} value={item.id}>{dateLabel(item.starts_at,true)} · {item.group__name}</option>)}
      </select></label>
      {trainings.error && <Empty error={trainings.error} retry={trainings.reload}/>}
    </Card>
    {choice ? <Marking key={choice} training={choice}/> : <Card><Empty text="Выберите занятие, чтобы открыть список спортсменов."/></Card>}
  </>;
}

function Marking({training}) {
  const {value,error,reload} = useData("attendance/" + training);
  const [draft,setDraft] = useState({});
  const [failure,setFailure] = useState("");
  const [status,setStatus] = useState("");
  const [busy,setBusy] = useState(false);
  const [query,setQuery] = useState("");
  if (!value) return <Card><Empty error={error} retry={reload}/></Card>;
  const shown = value.items.filter(item => matches(query,[item.name]));
  const changes = Object.fromEntries(value.items.filter(item => item.id in draft && draft[item.id] !== item.status).map(item => [item.id,draft[item.id]]));
  return <Card title="Отметки спортсменов" subtitle={value.future ? "Журнал откроется после начала тренировки." : "Измените статусы и сохраните журнал."}>
    {value.items.length > 0 && <ListControls query={query} setQuery={setQuery} placeholder="Найти спортсмена" clear={query ? () => setQuery("") : null}/>}
    {shown.length ? <Table headers={["Спортсмен","Отметка"]}>{shown.map(item => <tr key={item.id}><td>{item.name}</td><td>
      <select aria-label={"Статус · " + item.name} disabled={value.future || busy} value={draft[item.id] ?? item.status}
        onChange={e => {setStatus("");setDraft(prior => ({...prior,[item.id]:e.target.value}));}}>
        <option value="">Не отмечен</option><option value="present">Присутствовал</option><option value="absent">Отсутствовал</option><option value="excused">По уважительной причине</option>
      </select></td></tr>)}</Table> : <Empty text={value.items.length ? "Спортсмены по запросу не найдены." : "В группе нет спортсменов."}/>}
    {failure && <Empty error={failure}/>}
    {status && <p className="notice" role="status">{status}</p>}
    {!value.future && <button className="button primary standalone" disabled={busy || !Object.keys(changes).length} onClick={async () => {
      setBusy(true);setFailure("");setStatus("");
      try {await api("attendance/" + training,"POST",{marks:changes});reload();setStatus("Журнал сохранён.");}
      catch (err) {setFailure(err.message);} finally {setBusy(false);}
    }}>{busy ? "Сохраняем…" : "Сохранить отметки"}</button>}
  </Card>;
}

const documentKinds = {agreement:"Договор",insurance:"Страховой полис",medical:"Медицинская справка",other:"Прочее"};
const auditActions = {"document.download":"Скачивание","document.upload":"Загрузка","document.update":"Обновление","document.delete":"Удаление"};
const expirationLabels = {late:"Истёк",soon:"Скоро истекает",current:"Действует",neutral:"Без срока"};

function expiration(item, today, threshold) {
  if (!item.expires_on) return "neutral";
  if (item.expires_on < today) return "late";
  return item.expires_on <= threshold ? "soon" : "current";
}

export function Documents({demo}) {
  const {value,error,reload} = useData("documents");
  const athletes = useData("athletes");
  const log = useData("documents/audit");
  const [modal,setModal] = useState(null);
  const [remove,setRemove] = useState(null);
  const [failure,setFailure] = useState("");
  const [message,setMessage] = useState("");
  const [busy,setBusy] = useState(false);
  const [query,setQuery] = useState("");
  const [kind,setKind] = useState("");
  const [deadline,setDeadline] = useState("");
  const today = dateValue();
  const threshold = dateValue(new Date(Date.now() + 30 * 86400000));
  const items = value?.items || [];
  const shown = items.filter(item => (!kind || kind === item.kind) &&
    (!deadline || expiration(item,today,threshold) === deadline) && matches(query,[item.title,item.athlete__name,documentKinds[item.kind]]));
  const open = (item,isDelete=false) => {setFailure("");isDelete ? setRemove(item) : setModal(item);};
  const send = async (method,payload,item) => {
    setBusy(true);setFailure("");setMessage("");
    try {
      await api("documents" + (item?.id ? "/" + item.id : ""),method,payload);
      setModal(null);setRemove(null);
      setMessage(method === "DELETE" ? "Документ удалён." : "Документ сохранён.");
      reload();log.reload();
    } catch (err) {setFailure(err.message);}
    finally {setBusy(false);}
  };
  return <>
    <div className="notice"><FileLock2 size={19} aria-hidden="true"/>{demo ? "В демо используйте только вымышленные документы." : "Скачивание файлов доступно администраторам этого клуба."}</div>
    <Card>
      <div className="toolbar"><span>PDF, PNG, JPEG · до 8 МБ</span><button className="button primary" disabled={!value?.uploads} onClick={() => open({})}><Plus size={17}/>Загрузить документ</button></div>
      {items.length > 0 && <ListControls query={query} setQuery={setQuery} placeholder="Найти документ или спортсмена" clear={query || kind || deadline ? () => {setQuery("");setKind("");setDeadline("");} : null}>
        <FilterSelect label="Тип документа" value={kind} change={setKind} items={Object.entries(documentKinds)} all="Все типы"/>
        <FilterSelect label="Срок действия" value={deadline} change={setDeadline} items={[["late","Истёк"],["soon","До 30 дней"],["current","Больше 30 дней"],["neutral","Без срока"]]} all="Любой срок"/>
      </ListControls>}
      {message && <p className="notice success" role="status">{message}</p>}
      {!value ? <Empty error={error} retry={reload}/> : shown.length ? <Table headers={["Документ","Спортсмен","Тип","Срок действия",""]}>
        {shown.map(item => {
          const status = expiration(item,today,threshold);
          return <tr key={item.id}><td>{item.title}</td><td>{item.athlete__name}</td><td>{documentKinds[item.kind]}</td>
            <td><span className={"status " + status}>{expirationLabels[status]}</span>{item.expires_on && <small className="muted block">{dateLabel(item.expires_on)}</small>}</td>
            <td><div className="row-actions">
              <a className="icon-button" href={"/api/documents/" + item.id + "/download"} aria-label={"Скачать: " + item.title} title="Скачать" onClick={() => setTimeout(log.reload,800)}><Download size={18}/></a>
              <button className="icon-button" aria-label={"Изменить: " + item.title} title="Изменить" disabled={!value.uploads} onClick={() => open(item)}><Pencil size={17}/></button>
              <button className="icon-button destructive" aria-label={"Удалить: " + item.title} title="Удалить" onClick={() => open(item,true)}><Trash2 size={17}/></button>
            </div></td></tr>;
        })}
      </Table> : <Empty text={items.length ? "Документы по выбранным фильтрам не найдены." : "Документы пока не загружены."}/>}
    </Card>
    <Card title="Журнал доступа к документам">{log.value?.items.length ? <Table headers={["Действие","Номер записи","Пользователь","Когда"]}>
      {log.value.items.map((item,i) => <tr key={i}><td>{auditActions[item.action] || item.action}</td><td>{item.object_id}</td><td>{item.user__username || "—"}</td><td>{dateLabel(item.created_at,true)}</td></tr>)}
    </Table> : <Empty error={log.error} retry={log.reload} text="Событий пока нет."/>}</Card>
    {modal && <Modal title={modal.id ? "Изменить документ" : "Загрузить документ"} close={() => setModal(null)}><form className="stack" onSubmit={e => {
      e.preventDefault(); const data = new FormData(e.currentTarget);
      if (modal.id) {
        data.set("athlete",modal.athlete_id);data.set("kind",modal.kind);
        send("PATCH",Object.fromEntries(data),modal);
      } else send("POST",data,modal);
    }}>
      <label>Спортсмен<select name="athlete" aria-label="Спортсмен" disabled={Boolean(modal.id)} required defaultValue={modal.athlete_id ?? ""}><option value="">Выберите спортсмена…</option>
        {athletes.value?.items.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Тип<select name="kind" aria-label="Тип" disabled={Boolean(modal.id)} defaultValue={modal.kind || "agreement"}>{Object.entries(documentKinds).filter(([key]) => key !== "medical" || value?.medical).map(([key,label]) => <option key={key} value={key}>{label}</option>)}</select></label>
      <label>Название<input name="title" data-dialog-focus required maxLength="120" defaultValue={modal.title}/></label>
      <label>Действует до<input name="expires_on" type="date" defaultValue={modal.expires_on || ""}/></label>
      {!modal.id && <label className="upload-field">Файл<input name="file" type="file" accept="application/pdf,image/png,image/jpeg" required/><small>PDF, PNG, JPEG · до 8 МБ</small></label>}
      {(failure || athletes.error) && <Empty error={failure || athletes.error}/>}
      <button className="button primary" disabled={busy}>{busy ? "Сохраняем…" : "Сохранить документ"}</button>
    </form></Modal>}
    {remove && <DeleteModal selected={remove.title} busy={busy} failure={failure} close={() => setRemove(null)} remove={() => send("DELETE",undefined,remove)}/>}
  </>;
}

const leadStatuses={new:"Новая",contacted:"В работе",closed:"Закрыта"};

export function Leads() {
  const {value,error,reload} = useData("leads");
  const [remove,setRemove] = useState(null);
  const [failure,setFailure] = useState("");
  const [busy,setBusy] = useState(false);
  const [query,setQuery] = useState("");
  const [status,setStatus] = useState("");
  const items = value?.items || [];
  const shown = items.filter(item => (!status || item.status === status) && matches(query,[item.organization,item.name,item.email]));
  const change = async (item,method,data) => {
    setBusy(true);setFailure("");
    try {await api("leads/" + item.id,method,data);setRemove(null);reload();}
    catch (e) {setFailure(e.message);}
    finally {setBusy(false);}
  };
  return <Card subtitle="Контакты, оставленные через публичную форму подключения.">
    {failure && !remove && <Empty error={failure}/>}
    {items.length > 0 && <ListControls query={query} setQuery={setQuery} placeholder="Найти заявку" clear={query || status ? () => {setQuery("");setStatus("");} : null}>
      <FilterSelect label="Статус заявки" value={status} change={setStatus} items={Object.entries(leadStatuses)} all="Все статусы"/>
    </ListControls>}
    {!value ? <Empty error={error} retry={reload}/> : shown.length ? <Table headers={["Организация","Контакт","Дата","Статус",""]}>
      {shown.map(item => <tr key={item.id}><td>{item.organization}</td><td>{item.name}<small className="muted block">{item.email}</small></td><td>{dateLabel(item.created_at,true)}</td><td>
        <select disabled={busy} aria-label={"Статус · " + item.organization} value={item.status} onChange={e => change(item,"PATCH",{status:e.target.value})}>
          {Object.entries(leadStatuses).map(([key,label]) => <option value={key} key={key}>{label}</option>)}
        </select></td><td><button className="icon-button destructive" aria-label="Удалить" onClick={() => {setFailure("");setRemove(item);}}><Trash2 size={17}/></button></td></tr>)}
    </Table> : <Empty text={items.length ? "Заявки по запросу не найдены." : "Заявок пока нет."}/>}
    {remove && <DeleteModal selected={remove.organization} busy={busy} failure={failure} close={() => setRemove(null)} remove={() => change(remove,"DELETE")}/>}
  </Card>;
}
