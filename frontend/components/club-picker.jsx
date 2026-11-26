"use client";
import {useState} from "react";
import {MapPin, Search} from "lucide-react";

export function ClubPicker({clubs,selected,onSelect}) {
  const [query,setQuery] = useState("");
  const normalized = query.toLocaleLowerCase("ru").trim().replaceAll("ё","е");
  const result = clubs.filter(club => (club.name + " " + club.city).toLocaleLowerCase("ru").replaceAll("ё","е").includes(normalized));
  return <fieldset className="club-picker">
    <legend className="sr-only">Выберите клуб</legend>
    <label className="search-field"><Search size={19} aria-hidden="true"/><span className="sr-only">Поиск по названию или городу</span>
      <input type="search" value={query} placeholder="Название клуба или город" onChange={event => setQuery(event.target.value)}/>
    </label>
    <div className="club-options">
      {result.map(club => <label className="club-option" key={club.id}>
        <span><strong>{club.name}</strong>{club.city && <small><MapPin size={15} aria-hidden="true"/>{club.city}</small>}</span>
        <input name="club-choice" type="radio" checked={selected === club.id} onChange={() => onSelect(club.id)} aria-label={club.name}/>
      </label>)}
      {!result.length && <p className="empty" role="status">{clubs.length ? "Клубы по запросу не найдены." : "Сейчас в каталоге нет доступных клубов."}</p>}
    </div>
  </fieldset>;
}
