"use client";

import gsap from "gsap";
import {ScrollTrigger} from "gsap/ScrollTrigger";
import {useGSAP} from "@gsap/react";

gsap.registerPlugin(useGSAP, ScrollTrigger);

const reducedMotion = "(prefers-reduced-motion: reduce)";
const fullMotion = "(prefers-reduced-motion: no-preference)";

function signalMotion(value) {
  const html = document.documentElement;
  html.dataset.motion = value;
  return () => {if (html.dataset.motion === value) delete html.dataset.motion;};
}

export function useLandingMotion(root) {
  useGSAP(() => {
    const media = gsap.matchMedia(root.current);
    media.add(reducedMotion, () => signalMotion("reduced"));
    media.add(fullMotion, () => {
      const resetSignal = signalMotion("ready");
      gsap.timeline({defaults:{ease:"power3.out"}})
        .from("[data-hero-title]", {y:22,duration:.58,stagger:.09,clearProps:"transform"},0)
        .from("[data-hero-copy]", {y:10,opacity:.75,duration:.38,stagger:.07,clearProps:"transform,opacity"},.16)
        .from(".hero-photo img", {scale:1.045,duration:.95,clearProps:"transform"},0)
        .from(".hero-note", {y:16,opacity:.6,duration:.45,clearProps:"transform,opacity"},.35);

      for (const group of root.current.querySelectorAll("[data-reveal-group]")) {
        const items = group.querySelectorAll("[data-reveal]");
        gsap.from(items, {
          y:17,opacity:.55,duration:.40,stagger:.065,ease:"power2.out",clearProps:"transform,opacity",
          scrollTrigger:{trigger:group,start:"top 88%",once:true},
        });
      }
      return resetSignal;
    });
    return () => media.revert();
  }, {scope:root});
}

export function useWorkspaceMotion(root, section, available) {
  useGSAP(() => {
    if (!available) return;
    const media = gsap.matchMedia(root.current);
    media.add(fullMotion, () => {
      gsap.from(".page-head", {y:8,opacity:.75,duration:.24,ease:"power2.out",clearProps:"transform,opacity"});
    });
    return () => media.revert();
  }, {scope:root,dependencies:[section,available],revertOnUpdate:true});
}

export function useAccessMotion(root) {
  useGSAP(() => {
    const media = gsap.matchMedia(root.current);
    media.add(reducedMotion, () => signalMotion("reduced"));
    media.add(fullMotion, () => {
      gsap.from("[data-access-motion]",{y:12,opacity:.82,duration:.48,delay:.12,stagger:.07,ease:"power3.out",clearProps:"transform,opacity"});
      return signalMotion("ready");
    });
    return () => media.revert();
  },{scope:root});
}

export function useChartMotion(root, items) {
  useGSAP(() => {
    if (!items?.length || !root.current) return;
    const media = gsap.matchMedia(root.current);
    media.add(fullMotion, () => {
      gsap.from(".chart-fill > div", {
        scaleY:.42,transformOrigin:"bottom",duration:.31,stagger:{amount:.12},
        ease:"power2.out",clearProps:"transform,transformOrigin",
      });
    });
    return () => media.revert();
  }, {scope:root,dependencies:[items],revertOnUpdate:true});
}
