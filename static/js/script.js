// ResumeMatch — Vanilla JavaScript Interactivity & Fetch API

document.addEventListener("DOMContentLoaded", function () {
    initMobileNav();
    initThemeToggle();
    initExploreJobs();
    initResumeAnalyzer();
    initApplicationPreview();
    initProfileImagePreview();
});

function initProfileImagePreview() {
    const form = document.getElementById("profileImageForm");
    const fileInput = document.getElementById("id_profile_image");
    const previewImg = document.getElementById("profileImagePreview");
    const alertBox = document.getElementById("profileImageAlert");
    if (!form || !fileInput || !previewImg) return;

    const MAX_BYTES = 5 * 1024 * 1024;
    const ALLOWED_EXTS = [".jpg", ".jpeg", ".png"];

    function showImgAlert(msg, type) {
        if (!alertBox) return;
        alertBox.textContent = msg;
        alertBox.className = "alert alert-" + type;
        alertBox.classList.remove("hidden");
    }

    function validateImage(file) {
        if (!file) return false;
        const name = file.name.toLowerCase();
        const validExt = ALLOWED_EXTS.some(function (ext) {
            return name.endsWith(ext);
        });
        if (!validExt || file.size === 0) {
            showImgAlert("Please select a valid JPG, JPEG, or PNG image.", "error");
            return false;
        }
        if (file.size > MAX_BYTES) {
            showImgAlert("Image size exceeds the 5 MB limit.", "error");
            return false;
        }
        showImgAlert("Image ready to upload: " + file.name, "success");
        return true;
    }

    fileInput.addEventListener("change", function () {
        const file = fileInput.files && fileInput.files[0];
        if (!validateImage(file)) return;
        const reader = new FileReader();
        reader.onload = function (e) {
            previewImg.src = e.target.result;
        };
        reader.readAsDataURL(file);
    });

    form.addEventListener("submit", function (event) {
        const file = fileInput.files && fileInput.files[0];
        if (!validateImage(file)) {
            event.preventDefault();
        }
    });
}

function initApplicationPreview() {
    const btn = document.getElementById("previewApplicationBtn");
    const box = document.getElementById("applicationPreviewBox");
    const form = document.getElementById("jobApplicationForm");
    if (!btn || !box || !form) return;

    btn.addEventListener("click", function () {
        const name = (form.querySelector("[name='full_name']")?.value || "").trim();
        const email = (form.querySelector("[name='email']")?.value || "").trim();
        const phone = (form.querySelector("[name='phone']")?.value || "").trim();
        const qual = (form.querySelector("[name='highest_qualification']")?.value || "").trim();
        const exp = (form.querySelector("[name='work_experience']")?.value || "").trim();
        const stmt = (form.querySelector("[name='statement_of_interest']")?.value || "").trim();

        box.textContent =
            "Application Preview — Name: " + (name || "-") +
            " | Email: " + (email || "-") +
            " | Phone: " + (phone || "-") +
            " | Qualification: " + (qual || "-") +
            " | Experience: " + (exp || "-") +
            " | Statement: " + (stmt ? stmt.slice(0, 120) + (stmt.length > 120 ? "..." : "") : "-");
        box.classList.remove("hidden");
    });
}

function initMobileNav() {
    const toggleBtn = document.getElementById("navToggle");
    const mainNav = document.getElementById("mainNav");
    if (!toggleBtn || !mainNav) return;

    toggleBtn.addEventListener("click", function () {
        const isOpen = mainNav.classList.toggle("is-open");
        toggleBtn.setAttribute("aria-expanded", String(isOpen));
    });
}

function initExploreJobs() {
    const tableBody = document.getElementById("jobsTableBody");
    const filterForm = document.getElementById("jobFilterForm");
    if (!tableBody || !filterForm) return;

    const searchInput = document.getElementById("jobSearch");
    const categorySelect = document.getElementById("categoryFilter");
    const expSelect = document.getElementById("experienceFilter");
    const sortSelect = document.getElementById("sortJobs");
    const jobCountDisplay = document.getElementById("jobCountDisplay");
    const loadingState = document.getElementById("jobsLoadingState");
    const errorState = document.getElementById("jobsErrorState");
    const paginationContainer = document.getElementById("paginationContainer");

    let debounceTimer = null;

    // Toggle expandable job descriptions via event delegation
    tableBody.addEventListener("click", function (event) {
        const btn = event.target.closest(".toggle-desc-btn");
        if (!btn) return;

        const targetId = btn.getAttribute("data-target");
        const descBox = document.getElementById(targetId);
        if (!descBox) return;

        const isHidden = descBox.classList.toggle("hidden");
        btn.textContent = isHidden ? "Show Description" : "Hide Description";
        btn.setAttribute("aria-expanded", String(!isHidden));
    });

    function buildQueryParams(page) {
        const params = new URLSearchParams();
        const q = (searchInput.value || "").trim();
        const cat = categorySelect.value;
        const exp = expSelect.value;
        const sort = sortSelect.value;

        if (q) params.set("q", q);
        if (cat && cat !== "all") params.set("category", cat);
        if (exp && exp !== "all") params.set("experience", exp);
        if (sort && sort !== "default") params.set("sort", sort);
        if (page && page > 1) params.set("page", String(page));
        return params;
    }

    function renderJobsTable(jobs) {
        tableBody.innerHTML = "";
        if (!jobs.length) {
            const emptyRow = document.createElement("tr");
            const td = document.createElement("td");
            td.colSpan = 4;
            td.style.textAlign = "center";
            td.style.color = "var(--muted)";
            td.textContent = "No active job profiles match your current search or filter criteria.";
            emptyRow.appendChild(td);
            tableBody.appendChild(emptyRow);
            return;
        }

        jobs.forEach(function (job) {
            const tr = document.createElement("tr");
            tr.className = "job-row";
            tr.dataset.id = job.id;

            // Column 1: Title + toggle + detail link + description
            const tdTitle = document.createElement("td");
            const titleLink = document.createElement("a");
            titleLink.href = job.detail_url;
            titleLink.style.fontWeight = "700";
            titleLink.style.color = "var(--primary)";
            titleLink.style.textDecoration = "none";
            titleLink.textContent = job.title;
            tdTitle.appendChild(titleLink);

            const actionsDiv = document.createElement("div");
            actionsDiv.style.marginTop = "0.4rem";
            actionsDiv.style.display = "flex";
            actionsDiv.style.gap = "0.4rem";
            actionsDiv.style.flexWrap = "wrap";

            const toggleBtn = document.createElement("button");
            toggleBtn.type = "button";
            toggleBtn.className = "btn btn-secondary btn-sm toggle-desc-btn";
            toggleBtn.setAttribute("data-target", "desc-" + job.id);
            toggleBtn.setAttribute("aria-expanded", "false");
            toggleBtn.textContent = "Show Description";

            const detailBtn = document.createElement("a");
            detailBtn.href = job.detail_url;
            detailBtn.className = "btn btn-secondary btn-sm";
            detailBtn.textContent = "View Details";

            actionsDiv.appendChild(toggleBtn);
            actionsDiv.appendChild(detailBtn);
            tdTitle.appendChild(actionsDiv);

            const descDiv = document.createElement("div");
            descDiv.id = "desc-" + job.id;
            descDiv.className = "job-desc-box hidden";
            descDiv.textContent = job.description;
            tdTitle.appendChild(descDiv);

            // Column 2: Category
            const tdCat = document.createElement("td");
            tdCat.textContent = job.category;

            // Column 3: Experience Level
            const tdExp = document.createElement("td");
            tdExp.textContent = job.experience_level;

            // Column 4: Skills
            const tdSkills = document.createElement("td");
            const ul = document.createElement("ul");
            ul.className = "skill-list";
            job.skills.forEach(function (skillName) {
                const li = document.createElement("li");
                li.className = "skill-tag";
                li.textContent = skillName;
                ul.appendChild(li);
            });
            tdSkills.appendChild(ul);

            tr.appendChild(tdTitle);
            tr.appendChild(tdCat);
            tr.appendChild(tdExp);
            tr.appendChild(tdSkills);
            tableBody.appendChild(tr);
        });
    }

    function renderPagination(data) {
        paginationContainer.innerHTML = "";
        if (data.num_pages <= 1) return;

        const nav = document.createElement("nav");
        nav.className = "pagination";
        nav.setAttribute("aria-label", "Job profiles pagination");

        if (data.has_previous) {
            const prev = document.createElement("a");
            prev.href = "?" + buildQueryParams(data.previous_page).toString();
            prev.dataset.page = data.previous_page;
            prev.className = "btn btn-secondary btn-sm ajax-page-link";
            prev.textContent = "« Previous";
            nav.appendChild(prev);
        }

        const info = document.createElement("span");
        info.className = "pagination-info";
        info.textContent = "Page " + data.page + " of " + data.num_pages;
        nav.appendChild(info);

        if (data.has_next) {
            const next = document.createElement("a");
            next.href = "?" + buildQueryParams(data.next_page).toString();
            next.dataset.page = data.next_page;
            next.className = "btn btn-secondary btn-sm ajax-page-link";
            next.textContent = "Next »";
            nav.appendChild(next);
        }

        paginationContainer.appendChild(nav);
    }

    async function fetchJobs(page) {
        const params = buildQueryParams(page);
        if (loadingState) loadingState.classList.remove("hidden");
        if (errorState) errorState.classList.add("hidden");

        try {
            const response = await fetch("/api/jobs/?" + params.toString(), {
                headers: { "Accept": "application/json" }
            });
            if (!response.ok) {
                throw new Error("Server returned status " + response.status);
            }
            const data = await response.json();
            renderJobsTable(data.jobs);
            renderPagination(data);
            jobCountDisplay.textContent =
                "Showing " + data.jobs.length + " of " + data.total_matching +
                " matching job profiles (" + data.total_active_jobs + " total active)";
        } catch (err) {
            if (errorState) {
                errorState.textContent = "Unable to load filtered jobs right now. Please try again.";
                errorState.classList.remove("hidden");
            }
        } finally {
            if (loadingState) loadingState.classList.add("hidden");
        }
    }

    filterForm.addEventListener("submit", function (event) {
        event.preventDefault();
        fetchJobs(1);
    });

    searchInput.addEventListener("input", function () {
        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(function () {
            fetchJobs(1);
        }, 250);
    });

    categorySelect.addEventListener("change", function () { fetchJobs(1); });
    expSelect.addEventListener("change", function () { fetchJobs(1); });
    sortSelect.addEventListener("change", function () { fetchJobs(1); });

    paginationContainer.addEventListener("click", function (event) {
        const link = event.target.closest(".ajax-page-link");
        if (!link) return;
        event.preventDefault();
        const page = Number(link.dataset.page || 1);
        fetchJobs(page);
    });
}

function initResumeAnalyzer() {
    const form = document.getElementById("resumeAnalyzerForm");
    if (!form) return;

    const fileInput = document.getElementById("resumeFile");
    const uploadBox = document.getElementById("uploadBox");
    const fileInfoBox = document.getElementById("fileInfoBox");
    const fileNameEl = document.getElementById("fileName");
    const fileSizeEl = document.getElementById("fileSize");
    const alertBox = document.getElementById("analyzerAlert");
    const MAX_BYTES = 5 * 1024 * 1024;

    function showAlert(message, type) {
        alertBox.textContent = message;
        alertBox.className = "alert alert-" + type;
        alertBox.classList.remove("hidden");
    }

    function validateSelectedFile(file) {
        uploadBox.classList.remove("is-valid", "is-invalid");

        if (!file) {
            fileInfoBox.classList.add("hidden");
            return false;
        }

        const isPdf = file.name.toLowerCase().endsWith(".pdf");
        const sizeKb = (file.size / 1024).toFixed(1);

        fileNameEl.textContent = file.name;
        fileSizeEl.textContent = sizeKb + " KB";
        fileInfoBox.classList.remove("hidden");

        if (!isPdf || file.size === 0) {
            uploadBox.classList.add("is-invalid");
            showAlert("Invalid file selected. Please choose a non-empty PDF (.pdf) resume.", "error");
            return false;
        }

        if (file.size > MAX_BYTES) {
            uploadBox.classList.add("is-invalid");
            showAlert("File size exceeds the 5 MB maximum limit.", "error");
            return false;
        }

        uploadBox.classList.add("is-valid");
        showAlert("PDF file ready for upload: " + file.name, "success");
        return true;
    }

    fileInput.addEventListener("change", function () {
        const file = fileInput.files && fileInput.files[0];
        validateSelectedFile(file);
    });

    form.addEventListener("submit", function (event) {
        const file = fileInput.files && fileInput.files[0];
        if (!validateSelectedFile(file)) {
            event.preventDefault();
            if (!file) {
                uploadBox.classList.add("is-invalid");
                showAlert("Please select a PDF resume file before clicking Analyze Resume.", "error");
            }
        }
    });
}

function initThemeToggle() {
    const button = document.getElementById("themeToggle");
    if (!button) return;

    const themeSelect = document.getElementById("themeSelect");
    const label = button.querySelector("[data-theme-label]");
    const icon = button.querySelector("[data-theme-icon]");

    function renderToggle() {
        const isDark = document.body.dataset.theme === "dark";
        label.textContent = isDark ? "Light mode" : "Dark mode";
        icon.textContent = isDark ? "☀" : "☾";
    }

    renderToggle();
    button.hidden = false;
    button.addEventListener("click", function () {
        const theme = document.body.dataset.theme === "dark" ? "light" : "dark";
        document.body.dataset.theme = theme;
        document.cookie = "theme=" + theme + "; Path=/; Max-Age=2592000; SameSite=Lax";
        if (themeSelect) themeSelect.value = theme;
        renderToggle();
    });
}

