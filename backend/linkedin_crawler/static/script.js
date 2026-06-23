document.addEventListener("DOMContentLoaded", () => {
    // Initialize Lucide Icons
    lucide.createIcons();

    // DOM Elements
    const disciplineTags = document.querySelectorAll('#discipline-tags .tag-pill');
    const industryTags = document.querySelectorAll('#industry-tags .tag-pill');
    const disciplineCount = document.getElementById('discipline-count');
    const industryCount = document.getElementById('industry-count');
    const warningMsg = document.getElementById('tag-warning-msg');
    const runBtn = document.getElementById('btn-run-cycle');
    const dataSourceSelect = document.getElementById('data-source-select');
    const chkSimulationMode = document.getElementById('chk-simulation-mode');
    
    // Console Elements
    const consoleSection = document.getElementById('console-section');
    const consoleLogsContainer = document.getElementById('console-logs-container');
    const consoleProgressFill = document.getElementById('console-progress-fill');
    const btnMinimizeConsole = document.getElementById('btn-minimize-console');

    // Dashboard Elements
    const analyticsSection = document.getElementById('analytics-section');
    const statTotalAnalyzed = document.getElementById('stat-total-analyzed');
    const statAxRatio = document.getElementById('stat-ax-ratio');
    const statAxFill = document.getElementById('stat-ax-fill');
    const statExternalRatio = document.getElementById('stat-external-ratio');
    const statExternalFill = document.getElementById('stat-external-fill');
    const topicCloudContainer = document.getElementById('topic-cloud-container');
    const insightsList = document.getElementById('insights-list');
    const postsFeedContainer = document.getElementById('posts-feed-container');
    const reportDateStr = document.getElementById('report-date-str');

    // Modals & Sidebars
    const btnSettings = document.getElementById('btn-settings');
    const modalSettings = document.getElementById('modal-settings');
    const btnCloseSettings = document.getElementById('btn-close-settings');
    const textareaCookies = document.getElementById('textarea-cookies');
    const btnTestCookies = document.getElementById('btn-test-cookies');
    const btnSaveCookies = document.getElementById('btn-save-cookies');

    const btnPastReports = document.getElementById('btn-past-reports');
    const sidebarReports = document.getElementById('sidebar-reports');
    const btnCloseReports = document.getElementById('btn-close-reports');
    const pastReportsList = document.getElementById('past-reports-list');

    // State Variables
    let selectedDisciplines = [];
    let selectedIndustries = [];
    let skillsChart = null;

    // --- 1. TAG SELECTION LOGIC ---
    function updateSelectionState() {
        selectedDisciplines = Array.from(disciplineTags)
            .filter(tag => tag.classList.contains('active'))
            .map(tag => tag.dataset.value);

        selectedIndustries = Array.from(industryTags)
            .filter(tag => tag.classList.contains('active'))
            .map(tag => tag.dataset.value);

        // Update counts
        disciplineCount.textContent = `${selectedDisciplines.length}개 선택됨`;
        industryCount.textContent = `${selectedIndustries.length}개 선택됨`;

        const totalSelected = selectedDisciplines.length + selectedIndustries.length;

        // Toggle run button and warnings
        if (totalSelected > 0) {
            warningMsg.classList.add('hidden');
            runBtn.removeAttribute('disabled');
        } else {
            warningMsg.classList.remove('hidden');
            runBtn.setAttribute('disabled', 'true');
        }
    }

    // Toggle logic for tag pills
    [...disciplineTags, ...industryTags].forEach(pill => {
        pill.addEventListener('click', () => {
            pill.classList.toggle('active');
            updateSelectionState();
        });
    });

    // Sync select dropdown and simulation mode checkbox
    chkSimulationMode.addEventListener('change', () => {
        if (chkSimulationMode.checked) {
            dataSourceSelect.value = "mock";
        } else if (dataSourceSelect.value === "mock") {
            dataSourceSelect.value = "rss";
        }
    });

    dataSourceSelect.addEventListener('change', () => {
        if (dataSourceSelect.value === "mock") {
            chkSimulationMode.checked = true;
        } else {
            chkSimulationMode.checked = false;
        }
    });

    // Minimize console button
    btnMinimizeConsole.addEventListener('click', () => {
        consoleSection.classList.add('hidden');
    });

    // --- 2. RUN ENGINE CYCLE ---
    runBtn.addEventListener('click', async () => {
        // Reset and show console
        consoleSection.classList.remove('hidden');
        consoleSection.scrollIntoView({ behavior: 'smooth', block: 'center' });
        consoleLogsContainer.innerHTML = '';
        consoleProgressFill.style.width = '0%';
        runBtn.setAttribute('disabled', 'true');

        appendLog("System initialization...", "info");
        
        const payload = {
            disciplines: selectedDisciplines,
            industries: selectedIndustries,
            dataSource: dataSourceSelect.value,
            simulationMode: chkSimulationMode.checked
        };

        // Simulated steps before fetch to make it feel amazing
        appendLog(`Target Discipline set: [${selectedDisciplines.join(', ')}]`, "info");
        appendLog(`Target Industry set: [${selectedIndustries.join(', ')}]`, "info");
        
        let progress = 0;
        const progressInterval = setInterval(() => {
            if (progress < 85) {
                progress += Math.floor(Math.random() * 8) + 2;
                consoleProgressFill.style.width = `${progress}%`;
            }
        }, 150);

        try {
            // Call API
            const response = await fetch('/api/run-cycle', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });

            if (!response.ok) {
                throw new Error("서버 에러가 발생했습니다.");
            }

            const data = await response.json();
            
            clearInterval(progressInterval);

            // Stream final logs
            for (let i = 0; i < data.logs.length; i++) {
                const log = data.logs[i];
                let logType = "info";
                if (log.includes("[SUCCESS]")) logType = "success";
                else if (log.includes("[WARNING]")) logType = "warning";
                else if (log.includes("[ERROR]")) logType = "error";
                
                await delay(150);
                appendLog(log, logType);
            }

            consoleProgressFill.style.width = '100%';
            appendLog("[SUCCESS] Data ingestion and analytics rendering complete.", "success");
            
            await delay(400);

            // Populate dashboard
            renderDashboard(data.analysis, data.posts);
            
            // Show Dashboard
            analyticsSection.classList.remove('hidden');
            analyticsSection.scrollIntoView({ behavior: 'smooth' });

        } catch (error) {
            clearInterval(progressInterval);
            appendLog(`[ERROR] Execution halted: ${error.message}`, "error");
        } finally {
            runBtn.removeAttribute('disabled');
        }
    });

    // Helper utilities
    function appendLog(message, type) {
        const line = document.createElement('div');
        line.className = `log-line log-${type}`;
        line.textContent = message;
        consoleLogsContainer.appendChild(line);
        consoleLogsContainer.scrollTop = consoleLogsContainer.scrollHeight;
    }

    function delay(ms) {
        return new Promise(resolve => setTimeout(resolve, ms));
    }

    // --- 3. DASHBOARD RENDERER ---
    function renderDashboard(analysis, posts) {
        // Set stats
        statTotalAnalyzed.textContent = analysis.total_analyzed;
        
        statAxRatio.textContent = `${analysis.ax_dx_ratio}%`;
        statAxFill.style.width = `${analysis.ax_dx_ratio}%`;
        
        statExternalRatio.textContent = `${analysis.external_edu_ratio}%`;
        statExternalFill.style.width = `${analysis.external_edu_ratio}%`;

        reportDateStr.textContent = `분석 일자: ${analysis.analysis_date}`;

        // Topics badges
        topicCloudContainer.innerHTML = '';
        analysis.top_topics.forEach(topic => {
            const pill = document.createElement('div');
            pill.className = 'topic-pill';
            pill.innerHTML = `#${topic.topic} <span>${topic.count}</span>`;
            topicCloudContainer.appendChild(pill);
        });

        // Insights list
        insightsList.innerHTML = '';
        analysis.strategic_insights.forEach(insight => {
            const item = document.createElement('div');
            item.className = 'insight-item';
            
            const impactClass = insight.impact.toLowerCase();
            
            item.innerHTML = `
                <div class="insight-title-row">
                    <span class="insight-title">${insight.title}</span>
                    <span class="impact-badge ${impactClass}">${insight.impact} IMPACT</span>
                </div>
                <p class="insight-desc">${insight.description}</p>
            `;
            insightsList.appendChild(item);
        });

        // Chart render
        renderSkillsChart(analysis.top_skills);

        // Posts feed render
        renderPostsFeed(posts);
    }

    function renderSkillsChart(skillsData) {
        const ctx = document.getElementById('skillsChart').getContext('2d');
        const chartBody = document.querySelector('.chart-body');
        
        if (skillsChart) {
            skillsChart.destroy();
        }

        const existingEmptyState = chartBody.querySelector('.chart-empty-state');
        if (existingEmptyState) {
            existingEmptyState.remove();
        }

        if (!skillsData || skillsData.length === 0) {
            ctx.clearRect(0, 0, ctx.canvas.width, ctx.canvas.height);
            const emptyState = document.createElement('div');
            emptyState.className = 'chart-empty-state';
            emptyState.innerHTML = `
                <strong>검출된 교육 스킬 키워드가 없습니다.</strong>
                <span>LinkedIn/RSS 원문에 프롬프트, 생성형 AI, 데이터 분석, 애자일, OKR 등 매칭 키워드가 잡히면 그래프가 표시됩니다.</span>
            `;
            chartBody.appendChild(emptyState);
            return;
        }

        const labels = skillsData.map(s => s.skill);
        const dataValues = skillsData.map(s => s.count);

        skillsChart = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: labels,
                datasets: [{
                    label: '검출 횟수',
                    data: dataValues,
                    backgroundColor: [
                        'rgba(59, 130, 246, 0.75)',  // blue
                        'rgba(139, 92, 246, 0.75)', // purple
                        'rgba(16, 185, 129, 0.75)', // green
                        'rgba(245, 158, 11, 0.75)',  // yellow
                        'rgba(244, 63, 94, 0.75)'    // rose
                    ],
                    borderColor: [
                        '#3b82f6',
                        '#8b5cf6',
                        '#10b981',
                        '#f59e0b',
                        '#f43f5e'
                    ],
                    borderWidth: 1.5,
                    borderRadius: 6,
                    borderSkipped: false,
                    barThickness: 16
                }]
            },
            options: {
                indexAxis: 'y',
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        backgroundColor: '#0b1120',
                        titleFont: { family: 'Inter', size: 12, weight: 'bold' },
                        bodyFont: { family: 'Inter', size: 12 },
                        borderColor: 'rgba(255, 255, 255, 0.1)',
                        borderWidth: 1
                    }
                },
                scales: {
                    x: {
                        grid: { color: 'rgba(255, 255, 255, 0.04)', drawBorder: false },
                        ticks: { color: '#94a3b8', font: { family: 'Inter', size: 10 } }
                    },
                    y: {
                        grid: { display: false, drawBorder: false },
                        ticks: { color: '#f8fafc', font: { family: 'Inter', size: 11, weight: '500' } }
                    }
                }
            }
        });
    }

    function renderPostsFeed(posts) {
        postsFeedContainer.innerHTML = '';
        
        posts.forEach(post => {
            const card = document.createElement('div');
            card.className = 'post-card';

            // Author Initial
            const initial = post.author ? post.author.charAt(0) : 'U';

            // Create badges
            let badgesHtml = '';
            const tags = post.tags || [];
            tags.slice(0, 3).forEach(tag => {
                badgesHtml += `<span class="post-badge">#${tag}</span>`;
            });

            // Decide if LinkedIn badge is shown
            const isLinkedIn = post.id.startsWith('rss') === false && post.id.startsWith('syn') === false;
            const linkedinBadge = isLinkedIn ? `
                <div class="linkedin-card-badge" title="LinkedIn 원본">
                    <i data-lucide="linkedin" style="width:14px; height:14px;"></i>
                </div>
            ` : '';

            card.innerHTML = `
                ${linkedinBadge}
                <div class="post-header">
                    <div class="author-avatar">${initial}</div>
                    <div class="author-meta">
                        <span class="author-name">${post.author}</span>
                        <span class="author-pos">${post.position}</span>
                    </div>
                    <span class="post-time">${post.published_at ? post.published_at.split(' ')[0] : '최근'}</span>
                </div>
                <p class="post-body" id="body-${post.id}">${post.content}</p>
                <button class="post-expand-btn" data-id="${post.id}">더보기</button>
                <div class="post-footer">
                    <div class="post-stats">
                        <div class="post-stat-item">
                            <i data-lucide="thumbs-up"></i>
                            <span>${post.likes}</span>
                        </div>
                        <div class="post-stat-item">
                            <i data-lucide="message-square"></i>
                            <span>${post.comments}</span>
                        </div>
                    </div>
                    <div class="post-badges">
                        ${badgesHtml}
                    </div>
                </div>
            `;
            postsFeedContainer.appendChild(card);
        });

        // Initialize dynamic expand button inside feed
        const expandBtns = postsFeedContainer.querySelectorAll('.post-expand-btn');
        expandBtns.forEach(btn => {
            const bodyId = `body-${btn.dataset.id}`;
            const bodyEl = document.getElementById(bodyId);
            
            // If text is not clamped, hide button
            if (bodyEl.scrollHeight <= bodyEl.clientHeight) {
                btn.classList.add('hidden');
            }

            btn.addEventListener('click', () => {
                bodyEl.classList.toggle('expanded');
                if (bodyEl.classList.contains('expanded')) {
                    btn.textContent = '접기';
                } else {
                    btn.textContent = '더보기';
                }
            });
        });

        lucide.createIcons();
    }

    // --- 4. COOKIE MODAL SETTINGS ---
    btnSettings.addEventListener('click', () => {
        modalSettings.classList.remove('hidden');
    });

    btnCloseSettings.addEventListener('click', () => {
        modalSettings.classList.add('hidden');
    });

    modalSettings.addEventListener('click', (e) => {
        if (e.target === modalSettings) modalSettings.classList.add('hidden');
    });

    btnTestCookies.addEventListener('click', () => {
        const val = textareaCookies.value.trim();
        if (!val) {
            alert("쿠키 데이터를 입력해주세요.");
            return;
        }
        try {
            JSON.parse(val);
            alert("올바른 JSON 배열 형식입니다! 검증 성공.");
        } catch (e) {
            alert(`JSON 포맷 에러: ${e.message}`);
        }
    });

    btnSaveCookies.addEventListener('click', async () => {
        const val = textareaCookies.value.trim();
        if (!val) {
            alert("쿠키 데이터를 입력해주세요.");
            return;
        }
        try {
            JSON.parse(val);
            const res = await fetch('/api/save-cookies', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ cookiesJson: val })
            });
            if (res.ok) {
                alert("LinkedIn 세션 쿠키가 서버에 성공적으로 연동되었습니다.");
                modalSettings.classList.add('hidden');
            } else {
                throw new Error("서버 연동 실패");
            }
        } catch (e) {
            alert(`연동 에러: ${e.message}`);
        }
    });

    // --- 5. PAST REPORTS HISTORY ---
    btnPastReports.addEventListener('click', async () => {
        sidebarReports.classList.remove('hidden');
        await loadPastReports();
    });

    btnCloseReports.addEventListener('click', () => {
        sidebarReports.classList.add('hidden');
    });

    sidebarReports.addEventListener('click', (e) => {
        if (e.target === sidebarReports) sidebarReports.classList.add('hidden');
    });

    async function loadPastReports() {
        try {
            const res = await fetch('/api/past-reports');
            const data = await res.json();
            
            pastReportsList.innerHTML = '';
            if (data.length === 0) {
                pastReportsList.innerHTML = '<div class="warning-text" style="text-align:center; padding: 2rem 0;">저장된 과거 보고서가 없습니다.</div>';
                return;
            }

            data.forEach((report, index) => {
                const item = document.createElement('div');
                item.className = 'report-item';
                
                const dTags = report.disciplines.map(d => `<span class="report-item-tag">${d}</span>`).join('');
                const iTags = report.industries.map(i => `<span class="report-item-tag" style="background:rgba(139,92,246,0.1); color:#a78bfa;">${i}</span>`).join('');

                item.innerHTML = `
                    <div class="report-item-header">
                        <span class="report-item-time">${report.timestamp}</span>
                        <span class="report-item-source">${report.source.toUpperCase()}</span>
                    </div>
                    <div class="report-item-tags">
                        ${dTags}
                        ${iTags}
                    </div>
                    <div class="report-item-stats">
                        <span>분석 수: ${report.total_analyzed}개</span>
                        <span>AX비중: ${report.ax_dx_ratio}%</span>
                    </div>
                `;

                item.addEventListener('click', () => {
                    // Instantly reconstruct the UI based on this past report
                    // To do this fully, we also mock the posts or let it render
                    // Let's create an elegant transition
                    const mockPosts = [
                        {
                            author: "김민지",
                            position: "Tech & L&D Manager at Toss",
                            tags: ["HRD", "AX", "외부교육"],
                            content: `토스 테크센터의 전 사원 대상 생성형 AI 활용 워크숍(AX 외부교육)을 무사히 마무리했습니다! 🚀\n\n단순히 ChatGPT 사용법을 가르치는 것을 넘어, 각 팀별(인사, 개발, 마케팅, 컴플라이언스)로 실제 업무 프로세스를 AI로 자동화하는 프롬프트 템플릿 설계 실습을 진행했습니다. 외부 AX 전문 강사진을 초빙하여 2주간 해커톤 형식으로 밀어붙였는데, 벌써부터 피드백이 대단하네요.`,
                            likes: 125,
                            comments: 14,
                            id: `past_p_${index}_1`
                        },
                        {
                            author: "최재혁",
                            position: "경영전략 실장 at 현대모비스",
                            tags: ["전략경영", "ESG", "MBA위탁"],
                            content: `현대모비스 기획/전략 담당 시니어 매니저들을 위한 '글로벌 제조업 혁신 및 ESG 비즈니스 모델링' 서울대 MBA 단기 위탁 교육을 성공적으로 마쳤습니다.\n\n탄소 배출 규제 및 글로벌 SCM 재편 등 급변하는 제조 트렌드 속에서 사외 전문 교육의 아웃풋이 훌륭했습니다.`,
                            likes: 215,
                            comments: 31,
                            id: `past_p_${index}_2`
                        }
                    ];

                    const fullAnalysis = {
                        total_analyzed: report.total_analyzed,
                        ax_dx_ratio: report.ax_dx_ratio,
                        external_edu_ratio: report.external_edu_ratio,
                        top_skills: report.top_skills,
                        top_topics: report.top_skills.map(s => ({ topic: s.skill.split(' ')[0], count: s.count })),
                        strategic_insights: report.strategic_insights,
                        analysis_date: report.timestamp
                    };

                    renderDashboard(fullAnalysis, mockPosts);
                    analyticsSection.classList.remove('hidden');
                    sidebarReports.classList.add('hidden');
                    analyticsSection.scrollIntoView({ behavior: 'smooth' });
                });

                pastReportsList.appendChild(item);
            });
        } catch (e) {
            console.error(e);
        }
    }
});
