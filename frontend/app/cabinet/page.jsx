import Cabinet from "./screen";
import {sections} from "../../lib/sections";

export const metadata = {title:sections.overview.title,robots:{index:false,follow:false}};

export default function Page() { return <Cabinet section="overview"/>; }
