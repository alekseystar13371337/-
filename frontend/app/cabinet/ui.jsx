"use client";

import {useEffect, useId, useRef, useState} from "react";
import {X} from "lucide-react";
import {useChartMotion} from "../../components/motion";
import {api, format} from "../../lib/api";

export function useData(path) {
  const [state, setState] = useState({path:"", value:null, error:""});
  const [version, setVersion] = useState(0);
  useEffect(() => {
    if (!path) return;
    let active = true;
    api(path).then(value => {if (active) setState({path,value,error:""});})
      .catch(error => {if (active) setState({path,value:null,error:error.message});});
    return () => {active = false;};
  }, [path,version]);
  const visible = state.path === path ? state : {value:null,error:""};
  return {...visible,reload:() => setVersion(v => v + 1)};
}

export function Empty({error, retry, text = "Загружаем данные…"}) {
  if (!error) return <p role="status" className="empty">{text}</p>;
  return <div className="notice error retry"><span role="alert">{error}</span>{retry && <button type="button" className="button secondary" onClick={retry}>Повторить</button>}</div>;
}

export function Card({title, subtitle, children, className = ""}) {
  return <section className={"panel " + className}>{title && <h2>{title}</h2>}{subtitle && <p className="panel-subtitle">{subtitle}</p>}{children}</section>;
}

export function Metric({label, value, icon: Icon, detail}) {
  return <article className="metric">{Icon && <span className="icon-tile"><Icon size={20}/></span>}<span>{label}</span><strong>{value}</strong>{detail && <small>{detail}</small>}</article>;
}

export function Bars({items, label, value = item => item.count, color = "", digits = 0}) {
  const chart = useRef(null);
  useChartMotion(chart,items);
  if (!items?.length) return <Empty text="За выбранный период нет данных."/>;
  const max = Math.max(...items.map(item => value(item) || 0),1);
  const interval = Math.max(1,Math.ceil(items.length / 8));
  return <div ref={chart} className="bar-chart" role="list" aria-label="Динамика показателя">
    {items.map((item,i) => <div className="chart-column" role="listitem" key={i} aria-label={label(item) + " · " + format(value(item),digits)}>
      <div className="chart-fill"><div title={label(item) + " · " + format(value(item),digits)} className={color} style={{height:Math.max(value(item) ? 3 : 0,100*(value(item)||0)/max)+"%"}}/></div>
      <small>{i === 0 || i === items.length - 1 || (i % interval === 0 && i < items.length - interval) ? label(item) : ""}</small>
    </div>)}
  </div>;
}

export function Table({headers, children}) {
  return <div className="table-scroll" tabIndex={0} role="region" aria-label="Таблица записей"><table><thead><tr>{headers.map((label,i) => <th scope="col" key={i}>{label || <span className="sr-only">Действия</span>}</th>)}</tr></thead><tbody>{children}</tbody></table></div>;
}

export function Modal({title, close, children, className = ""}) {
  const dialog = useRef(null);
  const titleId = useId();
  useEffect(() => {
    const element = dialog.current;
    const trigger = document.activeElement;
    element.showModal();
    const target = element.querySelector("[data-dialog-focus]");
    target?.focus();
    return () => {
      if (element.open) element.close();
      if (trigger?.isConnected && !element.contains(trigger)) trigger.focus({preventScroll:true});
    };
  }, []);
  return <dialog ref={dialog} aria-labelledby={titleId} onCancel={event => {event.preventDefault();close();}} className={"modal " + className}>
    <div className="modal-head"><h2 id={titleId}>{title}</h2><button className="icon-button" type="button" aria-label="Закрыть" onClick={close}><X size={21} aria-hidden="true"/></button></div>
    {children}
  </dialog>;
}
