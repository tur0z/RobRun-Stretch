import { createRoot } from "react-dom/client";
import { App } from "./App";
import { connect } from "./bridge";
import "./styles.css";

connect().then(async (api) => {
  const initial = await api.state();
  createRoot(document.getElementById("root")!).render(<App api={api} initial={initial} />);
});
