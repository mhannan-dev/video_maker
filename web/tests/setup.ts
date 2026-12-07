import "@testing-library/jest-dom/vitest";
import {cleanup} from "@testing-library/react";
import {afterEach,beforeEach} from "vitest";
beforeEach(() => { try { localStorage.clear(); } catch { return; } });
afterEach(cleanup);
