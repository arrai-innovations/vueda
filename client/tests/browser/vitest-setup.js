// Every browser test renders with the default theme, its stylesheet, and its icons.
import "./browser.css";
import fontAwesomeFreeIcons from "@vueda/theme/vueda-tailwind/icons/fontAwesomeFree.js";
import "@vueda/theme/vueda-tailwind/index.js";
import { setIcons } from "@vueda/use/useIcons.js";

setIcons(fontAwesomeFreeIcons);
