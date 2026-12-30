(() => {
	const $ = (selector, root = document) => root.querySelector(selector);
	const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
	const inr = (n) => "₹" + Number(n).toLocaleString("en-IN", { maximumFractionDigits: 2 });

	async function call(method, values) {
		const body = new FormData();
		for (const [key, value] of Object.entries(values)) if (value != null) body.append(key, value);
		const headers = { Accept: "application/json" };
		if (window.frappe?.csrf_token && frappe.csrf_token !== "None") headers["X-Frappe-CSRF-Token"] = frappe.csrf_token;
		let response, data;
		try {
			response = await fetch("/api/method/donation_portal.api." + method, { method: "POST", body, headers });
			data = await response.json();
		} catch (e) {
			throw new Error(response?.status === 429 ? "Too many attempts. Please wait a while and try again." : "We could not reach the server. Please check your connection and try again.");
		}
		if (response.ok) return data.message;
		let message = "Something went wrong. Please try again.";
		try {
			const raw = JSON.parse(JSON.parse(data._server_messages)[0]).message;
			message = new DOMParser().parseFromString(raw, "text/html").body.textContent || message;
		} catch (e) {
			if (response.status === 429) message = "Too many attempts. Please wait a while and try again.";
		}
		throw new Error(message);
	}

	function showError(message) {
		const box = $("#dp-error");
		box.textContent = message || "";
		box.hidden = !message;
		if (message) box.scrollIntoView({ block: "center" });
	}

	async function busy(button, work) {
		button.disabled = true;
		showError();
		try {
			await work();
		} catch (e) {
			showError(e.message);
		} finally {
			button.disabled = false;
		}
	}

	const form = $("#dp-form");
	if (form) setUpForm();
	const status = $("#dp-status");
	if (status) setUpStatus(status.dataset.key);

	function setUpForm() {
		const config = JSON.parse($("#dp-config").textContent);
		const sections = $$("[data-step]", form);
		let step = 0;
		const passport = () => form.elements.passport_type.value;
		const amounts = $$("[data-purpose]", form);
		const basket = () => amounts.filter((i) => Number(i.value) > 0);
		const trustTotals = () => {
			const totals = new Map();
			for (const i of basket()) totals.set(i.dataset.trust, (totals.get(i.dataset.trust) || 0) + Number(i.value));
			return totals;
		};
		const total = () => basket().reduce((sum, i) => sum + Number(i.value), 0);

		function refresh() {
			$$("[data-only]", form).forEach((el) => (el.hidden = el.dataset.only !== passport()));
			$("#dp-total").textContent = inr(total());
			const foreign = passport() === "Foreign";
			$("#dp-next").textContent = step < 2 ? "Continue" : foreign ? "Send to our team" : "Continue to payment";
		}

		function show(next, focus = true) {
			step = next;
			sections.forEach((s, i) => (s.hidden = i !== step));
			$$("#dp-steps li").forEach((li, i) => {
				li.classList.toggle("on", i <= step);
				i === step ? li.setAttribute("aria-current", "step") : li.removeAttribute("aria-current");
			});
			$("#dp-back").hidden = step === 0;
			showError();
			if (step === 2) review();
			refresh();
			if (focus) {
				window.scrollTo(0, 0);
				$("h1", sections[step]).focus({ preventScroll: true });
			}
		}

		function review() {
			const table = document.createElement("table");
			table.className = "dp-table";
			const row = (left, right, tag = "td") => {
				const tr = table.insertRow();
				[left, right].forEach((value, i) => {
					const cell = document.createElement(tag);
					cell.textContent = value;
					if (i) cell.className = "dp-right";
					tr.append(cell);
				});
			};
			for (const [trust, sum] of trustTotals()) {
				row(trust, inr(sum), "th");
				basket().filter((i) => i.dataset.trust === trust).forEach((i) => row(i.dataset.label, inr(i.value)));
			}
			row("Total", inr(total()), "th");
			const who = document.createElement("p");
			who.textContent = `${form.elements.donor_name.value}, ${form.elements.email.value}`;
			$("#dp-review").replaceChildren(who, table);
			const large = config.scan_limit && [...trustTotals().values()].some((v) => v > config.scan_limit);
			$("#dp-scan").hidden = !(large && passport() === "Indian");
		}

		function problem() {
			if (step === 0) {
				let first;
				$$("input[required]", sections[0]).forEach((input) => {
					input.value = input.value.trim();
					const hidden = input.closest("[hidden]:not(section)");
					let bad = !hidden && !input.checkValidity();
					if (!hidden && input.name === "pan") bad = !/^[A-Z]{3}[ABCFGHJLPT][A-Z][0-9]{4}[A-Z]$/i.test(input.value);
					if (!hidden && input.name === "pincode") bad = !/^[1-9][0-9]{5}$/.test(input.value);
					if (!hidden && input.name === "mobile") bad = !/^[+]?[0-9]{8,15}$/.test(input.value.replace(/[ ()-]/g, ""));
					input.setAttribute("aria-invalid", bad);
					if (bad && !first) first = input;
				});
				if (first) {
					const label = $("span", first.closest("label")).textContent;
					first.focus();
					return first.value ? `Please check: ${label}.` : `Please fill in: ${label}.`;
				}
			}
			if (step === 1) {
				const wrong = amounts.find((i) => !i.validity.valid && i.validity.badInput || Number(i.value) < 0);
				if (wrong) return `Please check the amount for ${wrong.dataset.label}.`;
				if (!basket().length) return "Please enter an amount for at least one cause.";
				const low = passport() === "Indian" && basket().find((i) => Number(i.value) < config.minimum);
				if (low) return `The minimum for ${low.dataset.label} is ${inr(config.minimum)}.`;
			}
			if (step === 2 && passport() === "Indian" && !form.elements.consent.checked) {
				return "Please tick the box so we can contact you about your details if needed.";
			}
		}

		async function submit() {
			const data = Object.fromEntries([...new FormData(form)].filter(([, v]) => typeof v === "string"));
			data.consent = form.elements.consent.checked ? 1 : 0;
			data.items = basket().map((i) => ({ purpose: i.dataset.purpose, amount: Number(i.value) }));
			if (passport() === "Foreign") {
				const result = await call("submit_interest", { data: JSON.stringify(data) });
				form.hidden = $("#dp-steps").hidden = true;
				$("#dp-reference").textContent = result.reference;
				$("#dp-thanks").hidden = false;
				$("#dp-thanks h1").focus();
				return;
			}
			const file = $("#dp-scan").hidden ? null : form.elements.pan_scan.files[0];
			const result = await call("create_donation", { data: JSON.stringify(data), pan_scan: file });
			location.href = "/donation-status?key=" + encodeURIComponent(result.key) + "#pay";
		}

		form.addEventListener("input", refresh);
		form.addEventListener("submit", (event) => {
			event.preventDefault();
			const message = problem();
			if (message) return showError(message);
			step < 2 ? show(step + 1) : busy($("#dp-next"), submit);
		});
		$("#dp-back").addEventListener("click", () => show(step - 1));
		show(0, false);
	}

	function setUpStatus(key) {
		const reload = () => {
			history.replaceState(null, "", location.pathname + location.search);
			location.reload();
		};
		const pay = $("#dp-pay");
		const dialog = $("#dp-demo");

		async function start() {
			const result = await call("start_payment", { key });
			if (result.mode === "Paid") return reload();
			if (result.mode === "Demo") return dialog.showModal();
			await new Promise((resolve, reject) => {
				if (window.Razorpay) return resolve();
				const script = document.createElement("script");
				script.src = "https://checkout.razorpay.com/v1/checkout.js";
				script.onload = resolve;
				script.onerror = () => reject(new Error("The payment page could not be opened. Please try again."));
				document.head.append(script);
			});
			new Razorpay({
				...result.options,
				theme: { color: getComputedStyle(status).getPropertyValue("--dp-accent").trim() },
				handler: ({ razorpay_payment_id, razorpay_signature }) =>
					busy(pay, async () => {
						await call("finish_razorpay", { key, razorpay_payment_id, razorpay_signature });
						reload();
					}),
				modal: { ondismiss: () => call("report_failure", { key }).then(reload, reload) },
			}).open();
		}

		if (pay) {
			pay.addEventListener("click", () => busy(pay, start));
			if (location.hash === "#pay") {
				history.replaceState(null, "", location.pathname + location.search);
				busy(pay, start);
			}
		}
		$$("[data-success]", dialog).forEach((button) =>
			button.addEventListener("click", () => {
				$$("[data-success]", dialog).forEach((b) => (b.disabled = true));
				call("finish_demo", { key, success: button.dataset.success }).then(reload, (e) => {
					dialog.close();
					showError(e.message);
				});
			})
		);
		const scan = $("#dp-scan-form");
		scan?.addEventListener("submit", (event) => {
			event.preventDefault();
			busy($("button", scan), async () => {
				await call("upload_scan", { key, pan_scan: scan.elements.pan_scan.files[0] });
				reload();
			});
		});
	}
})();
