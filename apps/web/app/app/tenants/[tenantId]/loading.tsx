// The skeleton of job BW for this part of the workspace: a loading file is what makes the fallback show when you move between pages of the same part (see app/app/loading.tsx). It is ONE boundary for the whole workspace, and the very same file as the one above it, so
// the browser gets its code once: the small client frame shows the shape the address asks for, the shapes are drawn on the server (job fast-taps).
export { default } from "@/app/app/loading";
