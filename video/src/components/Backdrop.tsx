import { AbsoluteFill } from "remotion";
import { C } from "../theme";

/** Kanvas abu polos (--background), seperti latar aplikasi. Tanpa gradien. */
export const Backdrop: React.FC = () => <AbsoluteFill style={{ background: C.background }} />;
