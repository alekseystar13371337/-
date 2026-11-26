"use client";
import Link from "next/link";
import Image from "next/image";
import {useRef} from "react";
import {ArrowLeft} from "lucide-react";
import {Brand} from "./brand";
import {useAccessMotion} from "./motion";

export function AccessFrame({mode,children}) {
  const root = useRef(null);
  useAccessMotion(root);
  return <div className="access-page" ref={root}>
    <a className="skip-link" href="#access-content">К содержанию</a>
    <header className="access-header"><Link href="/" className="access-brand"><Brand/></Link>
      <Link className="button secondary" href={mode === "login" ? "/register" : "/login"}>{mode === "login" ? "Регистрация" : "Войти"}</Link>
    </header>
    <main className="access-layout" id="access-content" tabIndex={-1}>
      <aside className="access-visual">
        <Image src="/media/club-training.webp" alt="" fill sizes="(max-width: 740px) 1px, 45vw"/>
        <div className="access-caption" data-access-motion><span>Спорт-Админ.РФ</span><p>Ваши клубы.<br/><em>Ваши тренировки.</em></p></div>
      </aside>
      <div className="access-content" data-access-motion><Link className="access-back" href="/"><ArrowLeft size={17} aria-hidden="true"/>На главную</Link>{children}</div>
    </main>
  </div>;
}
