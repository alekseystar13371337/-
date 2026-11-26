import Cabinet from "../screen";
import {sections} from "../../../lib/sections";

export async function generateMetadata({params}) {
  const {section} = await params;
  const item = Object.hasOwn(sections,section) ? sections[section] : null;
  return {title:item?.title || "Раздел не найден",robots:{index:false,follow:false}};
}

export default async function Page({params}) {
  const {section} = await params;
  return <Cabinet section={section}/>;
}
