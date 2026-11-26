import {Activity} from "lucide-react";

export const BRAND = "Спорт-Админ.РФ";

export function Brand() {
  return <span className="brand" aria-label={BRAND}>
    <span className="brand-icon"><Activity aria-hidden="true" size={22} strokeWidth={2.5}/></span>
    <span className="brand-text">Спорт-Админ<span className="brand-domain">.РФ</span></span>
  </span>;
}
