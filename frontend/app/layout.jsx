import "./globals.css";
import "./public.css";
import "./workspace.css";
import "./access.css";
import {BRAND} from "../components/brand";

export const metadata = {
  title: {default: BRAND + " · Управление спортивным клубом", template:"%s · " + BRAND},
  description: "Спортсмены, группы, тренировки, документы и аналитика в одном кабинете.",
};

export default function RootLayout({children}) {
  return <html lang="ru"><body>{children}</body></html>;
}
