import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { KhmerLibrary } from "./KhmerLibrary";
import { library, settings, type Profile } from "@/lib/khmerLibrary";

const a: Profile = {
  name: "Dara", gender: "male", style: "Comedy", id: "kmv-123", speed: 1,
  emotion: "Natural", tone: "Natural", pause_ms: 0, origin: "Designed", seed: 2, design: "Lively", revision: "abc",
};
const b: Profile = { ...a, gender: "female", name: "Malis", id: "kmv-456", style: "Educational" };
const catalog = { profiles:[a,b], styles:["Comedy","Educational","Storytelling"], tones:["Natural","Soft"],
  emotions:["Natural","Calm"], comparison:"សួស្តី។" };
const props = () => ({dark:false, text:"ជំរាបសួរ។", onTake:vi.fn(), onText:vi.fn(), onBusy:vi.fn()});
const button = (name:string) => screen.getByRole("button",{name});

beforeEach(() => {
  const data = new Map<string, string>();
  vi.stubGlobal("localStorage", {getItem:(k:string)=>data.get(k) ?? null,
    setItem:(k:string,v:string)=>data.set(k,v), removeItem:(k:string)=>data.delete(k)});
  vi.spyOn(library,"list").mockResolvedValue(catalog);
  vi.spyOn(HTMLMediaElement.prototype,"play").mockResolvedValue();
  vi.spyOn(HTMLMediaElement.prototype,"pause").mockImplementation(() => {});
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
  URL.createObjectURL = () => "blob:test";
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("local Khmer library", () => {
  it("previews independently, filters, switches and renders the selected profile", async () => {
    const p = props();
    vi.spyOn(library,"render").mockResolvedValue(new Blob(["test"]));
    render(<KhmerLibrary {...p}/>);
    await screen.findByText("Dara",{selector:".kl-select strong"});
    fireEvent.click(button("Preview Malis"));
    expect(HTMLMediaElement.prototype.play).toHaveBeenCalled();
    expect(button("Select Dara")).toHaveAttribute("aria-pressed","true");
    fireEvent.change(screen.getByLabelText("Filter gender"),{target:{value:"female"}});
    expect(screen.queryByLabelText("Select Dara")).toBeNull();
    fireEvent.click(button("Select Malis"));
    expect(localStorage.getItem("speechlab.khmer.voice")).toBe(b.id);
    fireEvent.click(button("Use comparison text"));
    expect(p.onText).toHaveBeenCalledWith(catalog.comparison);
    fireEvent.change(screen.getByLabelText("Speed"),{target:{value:"1.25"}});
    fireEvent.change(screen.getByLabelText("Extra pause"),{target:{value:"450"}});
    fireEvent.change(screen.getByLabelText("Tone"),{target:{value:"Soft"}});
    fireEvent.click(button("Generate narration"));
    expect(await screen.findByRole("link",{name:"WAV"})).toHaveAttribute("download","Malis-khmer.wav");
    expect(library.render).toHaveBeenCalledWith(b.id,p.text,{...settings(b), speed:1.25, pause_ms:450, tone:"Soft"});
    expect(p.onBusy.mock.calls).toEqual([[true],[false]]);
    fireEvent.click(button("Reset"));
    expect(screen.getByLabelText("Speed")).toHaveValue("1");
  });
  it("loads saved comparisons without queueing the model and renders changed settings", async () => {
    vi.spyOn(library,"comparison").mockResolvedValue(new Blob(["stored"]));
    vi.spyOn(library,"render").mockResolvedValue(new Blob(["changed"]));
    render(<KhmerLibrary {...props()} text={catalog.comparison}/>);
    fireEvent.click(await screen.findByText("Load saved narration"));
    expect(await screen.findByRole("link",{name:"WAV"})).toBeVisible();
    expect(library.comparison).toHaveBeenCalledWith(a);
    expect(library.render).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Speed"),{target:{value:"1.1"}});
    fireEvent.click(button("Generate narration"));
    await waitFor(()=>expect(library.render).toHaveBeenCalledWith(a.id,catalog.comparison,expect.objectContaining({speed:1.1})));
  });
  it("requires permission before saving an imported recording and surfaces errors", async () => {
    vi.spyOn(library,"upload").mockRejectedValue(new Error("Too quiet"));
    render(<KhmerLibrary {...props()}/>);
    fireEvent.click(await screen.findByText("Import"));
    const modal=within(screen.getByRole("dialog"));
    const file=new File(["test"],"my.wav",{type:"audio/wav"});
    fireEvent.change(modal.getByLabelText("Name"),{target:{value:"Mine"}});
    await userEvent.upload(modal.getByLabelText("Reference audio"),file);
    expect(button("Create profile")).toBeDisabled();
    fireEvent.click(modal.getByRole("checkbox"));
    expect(button("Create profile")).toBeEnabled();
    fireEvent.submit(button("Create profile").closest("form")!);
    expect(await screen.findByRole("alert")).toHaveTextContent("Too quiet");
    expect(library.upload).toHaveBeenCalledWith(expect.objectContaining({name:"Mine"}),file,true);
    fireEvent.click(button("Cancel"));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
  it("designs, edits and deletes a profile", async () => {
    vi.spyOn(library,"design").mockResolvedValue(b);
    vi.spyOn(library,"save").mockResolvedValue(b);
    vi.spyOn(library,"remove").mockResolvedValue();
    render(<KhmerLibrary {...props()}/>);
    fireEvent.click(await screen.findByText("Design voice"));
    fireEvent.change(screen.getByLabelText("Name"),{target:{value:"Malis"}});
    fireEvent.change(screen.getByLabelText("Voice description"),{target:{value:"Gentle, clear"}});
    fireEvent.click(button("Create profile"));
    await waitFor(()=>expect(button("Select Malis")).toHaveAttribute("aria-pressed","true"));
    expect(library.design).toHaveBeenCalledWith(expect.objectContaining({name:"Malis"}),"Gentle, clear");
    fireEvent.click(button("Edit profile"));
    fireEvent.change(screen.getByLabelText("Name"),{target:{value:"New"}});
    fireEvent.click(button("Save profile"));
    await waitFor(()=>expect(screen.queryByRole("dialog")).toBeNull());
    expect(library.save).toHaveBeenCalledWith(b.id,expect.objectContaining({name:"New"}));
    fireEvent.click(button("Delete profile"));
    fireEvent.click(within(screen.getByRole("dialog")).getByText("Delete profile"));
    await waitFor(()=>expect(library.remove).toHaveBeenCalledWith(b.id));
  });
});
