import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";
import { mockFetch } from "../testing";

test("asks for a token when none is stored, then stores it", async () => {
  mockFetch([{ path: "/api/businesses", body: [] }]);
  render(<App />);
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Token quản trị"), "tok");
  await user.click(screen.getByRole("button", { name: "Vào Studio" }));
  expect(sessionStorage.getItem("controlToken")).toBe("tok");
  expect(await screen.findByText("Chưa có doanh nghiệp nào")).toBeInTheDocument();
});

test("a 401 from the API brings the token screen back", async () => {
  sessionStorage.setItem("controlToken", "cu");
  mockFetch([{ path: "/api/businesses", status: 401, body: { detail: "Thiếu hoặc sai token quản trị" } }]);
  render(<App />);
  expect(await screen.findByLabelText("Token quản trị")).toBeInTheDocument();
  expect(sessionStorage.getItem("controlToken")).toBeNull();
});
