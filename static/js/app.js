/**
 * 天気予測アプリケーションのフロントエンドロジック
 */
class WeatherApp {
    constructor() {
        this.prefectureSelect = document.getElementById('prefecture');
        this.citySelect = document.getElementById('city');
        this.predictBtn = document.getElementById('predictBtn');
        this.loading = document.getElementById('loading');
        this.error = document.getElementById('error');
        this.results = document.getElementById('results');

        this.charts = {
            temperature: null,
            humidity: null,
            weather: null
        };

        this.init();
    }

    /**
     * 日付をyyyy/mm/dd形式にフォーマット
     */
    formatDate(dateStr) {
        const date = new Date(dateStr);
        const year = date.getFullYear();
        const month = String(date.getMonth() + 1).padStart(2, '0');
        const day = String(date.getDate()).padStart(2, '0');
        return `${year}/${month}/${day}`;
    }

    init() {
        this.loadAreas();
        this.setupEventListeners();
    }

    setupEventListeners() {
        this.prefectureSelect.addEventListener('change', () => {
            this.onPrefectureChange();
        });

        this.citySelect.addEventListener('change', () => {
            this.predictBtn.disabled = !this.citySelect.value;
        });

        this.predictBtn.addEventListener('click', () => {
            this.executePrediction();
        });

        // タブ切り替え
        document.querySelectorAll('.tab-btn').forEach(btn => {
            btn.addEventListener('click', (e) => {
                this.switchTab(e.target.dataset.tab);
            });
        });
    }

    async loadAreas() {
        try {
            const response = await fetch('/api/areas');
            const data = await response.json();

            if (data.error) {
                this.showError(data.error);
                return;
            }

            // 都道府県（offices）を取得
            if (data.offices) {
                Object.entries(data.offices).forEach(([code, info]) => {
                    const option = document.createElement('option');
                    option.value = code;
                    option.textContent = info.name;
                    this.prefectureSelect.appendChild(option);
                });
            }
        } catch (err) {
            this.showError('地域コードの取得に失敗しました');
        }
    }

    async onPrefectureChange() {
        const prefectureCode = this.prefectureSelect.value;

        // 市区町村をリセット
        this.citySelect.innerHTML = '<option value="">選択してください</option>';
        this.citySelect.disabled = !prefectureCode;
        this.predictBtn.disabled = true;

        if (!prefectureCode) return;

        try {
            const response = await fetch(`/api/areas/${prefectureCode}/cities`);
            const cities = await response.json();

            if (cities.error) {
                this.showError(cities.error);
                return;
            }

            // 市区町村がない場合は都道府県コードを直接使用
            if (Object.keys(cities).length === 0) {
                const option = document.createElement('option');
                option.value = prefectureCode;
                option.textContent = this.prefectureSelect.options[this.prefectureSelect.selectedIndex].text;
                this.citySelect.appendChild(option);
                this.citySelect.value = prefectureCode;
                this.predictBtn.disabled = false;
            } else {
                Object.entries(cities).forEach(([code, info]) => {
                    const option = document.createElement('option');
                    option.value = code;
                    option.textContent = info.name;
                    this.citySelect.appendChild(option);
                });
                this.citySelect.disabled = false;
            }
        } catch (err) {
            this.showError('市区町村の取得に失敗しました');
        }
    }

    async executePrediction() {
        const areaCode = this.citySelect.value;

        if (!areaCode) {
            this.showError('地域を選択してください');
            return;
        }

        this.hideError();
        this.loading.style.display = 'block';
        this.results.style.display = 'none';

        try {
            const response = await fetch('/api/predict', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    area_code: areaCode,
                    days: 60
                })
            });

            const data = await response.json();

            if (data.error) {
                this.showError(data.error);
                return;
            }

            this.renderCharts(data);
            this.results.style.display = 'block';

        } catch (err) {
            this.showError('予測の実行に失敗しました');
        } finally {
            this.loading.style.display = 'none';
        }
    }

    renderCharts(data) {
        this.renderTemperatureChart(data.temperature);
        this.renderHumidityChart(data.humidity);
        this.renderWeatherTable(data.weather);
    }

    renderTemperatureChart(temperatureData) {
        const ctx = document.getElementById('temperatureChart').getContext('2d');

        if (this.charts.temperature) {
            this.charts.temperature.destroy();
        }

        const labels = temperatureData.map(d => this.formatDate(d.date));
        const temperatures = temperatureData.map(d => d.temperature);
        const lowerBounds = temperatureData.map(d => d.lower_bound);
        const upperBounds = temperatureData.map(d => d.upper_bound);

        this.charts.temperature = new Chart(ctx, {
            type: 'line',
            data: {
                labels: labels,
                datasets: [
                    {
                        label: '予測気温',
                        data: temperatures,
                        borderColor: 'rgb(255, 99, 132)',
                        backgroundColor: 'rgba(255, 99, 132, 0.1)',
                        tension: 0.4
                    },
                    {
                        label: '信頼区間（上限）',
                        data: upperBounds,
                        borderColor: 'rgba(255, 99, 132, 0.3)',
                        borderDash: [5, 5],
                        fill: false,
                        pointRadius: 0
                    },
                    {
                        label: '信頼区間（下限）',
                        data: lowerBounds,
                        borderColor: 'rgba(255, 99, 132, 0.3)',
                        borderDash: [5, 5],
                        fill: '-1',
                        backgroundColor: 'rgba(255, 99, 132, 0.1)',
                        pointRadius: 0
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: true,
                plugins: {
                    title: {
                        display: true,
                        text: '気温予測（60日間）'
                    },
                    legend: {
                        display: true
                    }
                },
                scales: {
                    x: {
                        ticks: {
                            maxTicksLimit: 10
                        }
                    },
                    y: {
                        title: {
                            display: true,
                            text: '気温 (℃)'
                        }
                    }
                }
            }
        });
    }

    renderHumidityChart(humidityData) {
        const ctx = document.getElementById('humidityChart').getContext('2d');

        if (this.charts.humidity) {
            this.charts.humidity.destroy();
        }

        const labels = humidityData.map(d => this.formatDate(d.date));
        const humidity = humidityData.map(d => d.humidity);
        const lowerBounds = humidityData.map(d => d.lower_bound);
        const upperBounds = humidityData.map(d => d.upper_bound);

        this.charts.humidity = new Chart(ctx, {
            type: 'line',
            data: {
                labels: labels,
                datasets: [
                    {
                        label: '予測湿度',
                        data: humidity,
                        borderColor: 'rgb(54, 162, 235)',
                        backgroundColor: 'rgba(54, 162, 235, 0.1)',
                        tension: 0.4
                    },
                    {
                        label: '信頼区間（上限）',
                        data: upperBounds,
                        borderColor: 'rgba(54, 162, 235, 0.3)',
                        borderDash: [5, 5],
                        fill: false,
                        pointRadius: 0
                    },
                    {
                        label: '信頼区間（下限）',
                        data: lowerBounds,
                        borderColor: 'rgba(54, 162, 235, 0.3)',
                        borderDash: [5, 5],
                        fill: '-1',
                        backgroundColor: 'rgba(54, 162, 235, 0.1)',
                        pointRadius: 0
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: true,
                plugins: {
                    title: {
                        display: true,
                        text: '湿度予測（60日間）'
                    },
                    legend: {
                        display: true
                    }
                },
                scales: {
                    x: {
                        ticks: {
                            maxTicksLimit: 10
                        }
                    },
                    y: {
                        title: {
                            display: true,
                            text: '湿度 (%)'
                        },
                        min: 0,
                        max: 100
                    }
                }
            }
        });
    }

    renderWeatherTable(weatherData) {
        const tbody = document.getElementById('weatherTableBody');
        tbody.innerHTML = '';

        const weatherMapping = {
            101: { name: '晴れ', icon: '☀️', class: 'weather-sunny' },
            200: { name: '曇り', icon: '☁️', class: 'weather-cloudy' },
            300: { name: '雨', icon: '🌧️', class: 'weather-rainy' },
            400: { name: '雪', icon: '⛄', class: 'weather-snowy' }
        };

        weatherData.forEach(item => {
            const weather = weatherMapping[item.weather_code] || { name: '不明', icon: '❓', class: '' };
            const probability = Math.round(item.probability * 100);

            const row = document.createElement('tr');
            row.innerHTML = `
                <td>${this.formatDate(item.date)}</td>
                <td>
                    <span class="weather-icon ${weather.class}">${weather.icon}</span>
                    ${weather.name}
                </td>
                <td>
                    ${probability}%
                    <div class="probability-bar">
                        <div class="probability-fill" style="width: ${probability}%"></div>
                    </div>
                </td>
            `;
            tbody.appendChild(row);
        });
    }

    switchTab(tabName) {
        // タブボタンのアクティブ状態を切り替え
        document.querySelectorAll('.tab-btn').forEach(btn => {
            btn.classList.remove('active');
            if (btn.dataset.tab === tabName) {
                btn.classList.add('active');
            }
        });

        // タブコンテンツの表示を切り替え
        document.querySelectorAll('.tab-pane').forEach(pane => {
            pane.classList.remove('active');
        });
        document.getElementById(`${tabName}-tab`).classList.add('active');
    }

    showError(message) {
        this.error.textContent = message;
        this.error.style.display = 'block';
    }

    hideError() {
        this.error.style.display = 'none';
    }
}

// アプリケーション起動
document.addEventListener('DOMContentLoaded', () => {
    new WeatherApp();
});
