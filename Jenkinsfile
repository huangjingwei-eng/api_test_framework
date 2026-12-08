pipeline {
    agent any

    options {
        // 保留最近 10 次构建，避免磁盘被占满
        buildDiscarder(logRotator(numToKeepStr: '10'))
        // 构建超时保护，防止卡死
        timeout(time: 20, unit: 'MINUTES')
    }

    stages {
        stage('Checkout') {
            steps {
                // 从 GitHub 拉取代码，Jenkinsfile 本身也在这里被读取
                checkout scm
            }
        }

        stage('Prepare Python Env') {
            steps {
                sh '''
                    cd "$WORKSPACE"
                    # 只在 venv 不存在时创建，避免每次重建
                    if [ ! -d venv ]; then
                        python3 -m venv venv
                    fi
                    source venv/bin/activate
                    pip install --upgrade pip -q
                '''
            }
        }

        stage('Install Dependencies') {
            steps {
                sh '''
                    cd "$WORKSPACE"
                    source venv/bin/activate
                    # 用 requirements.txt 的哈希做标记，依赖没变就跳过安装
                    REQ_HASH=$(md5sum requirements.txt | cut -d' ' -f1)
                    STAMP=venv/.req_hash
                    if [ ! -f "$STAMP" ] || [ "$(cat $STAMP)" != "$REQ_HASH" ]; then
                        echo "requirements.txt changed, installing..."
                        pip install -r requirements.txt -q
                        echo "$REQ_HASH" > "$STAMP"
                    else
                        echo "requirements.txt unchanged, skip install"
                    fi
                '''
            }
        }

        stage('Run Tests') {
            steps {
                sh '''
                    cd "$WORKSPACE"
                    source venv/bin/activate
                    pytest --alluredir=allure-results
                '''
            }
        }

        stage('Generate Allure Report') {
            steps {
                // 调用 Allure 插件，路径与 pytest 的 --alluredir 保持一致
                allure includeProperties: false, jdk: '',
                       results: [[path: 'allure-results']]
            }
        }
    }

    post {
        success {
            script {
                sendFeishuNotify(true)
            }
        }
        failure {
            script {
                sendFeishuNotify(false)
            }
        }
        always {
            // 可选：归档 allure-results，方便排查
            archiveArtifacts artifacts: 'allure-results/**', allowEmptyArchive: true
        }
    }
}

// ---------- 飞书通知函数 ----------
def sendFeishuNotify(boolean success) {
    def jobName   = env.JOB_NAME
    def buildNum  = env.BUILD_NUMBER
    def buildUrl  = env.BUILD_URL
    // Allure 报告的标准外网访问路径
    def reportUrl = "${BUILD_URL}allure/"
    def status    = success ? '成功' : '失败'
    def color     = success ? 'green' : 'red'

    // 飞书富文本消息（post），比消息卡片简单可靠
    def jsonBody = """
    {
        "msg_type": "post",
        "content": {
            "post": {
                "zh_CN": {
                    "title": "Jenkins 构建${status}通知",
                    "content": [
                        [
                            {"tag": "text", "text": "任务: ${jobName}\\n"},
                            {"tag": "text", "text": "编号: #${buildNum}\\n"},
                            {"tag": "text", "text": "状态: ${status}\\n"}
                        ],
                        [
                            {"tag": "a", "text": "点击查看 Allure 报告", "href": "${reportUrl}"}
                        ]
                    ]
                }
            }
        }
    }
    """

    // 从 Jenkins 凭据中读取飞书 Webhook，凭据 ID 需与你创建的一致
    withCredentials([string(credentialsId: 'FEISHU_WEBHOOK_URL', variable: 'WEBHOOK_URL')]) {
        sh """
            curl -s -X POST \\
              -H 'Content-Type: application/json' \\
              -d '${jsonBody}' \\
              "\$WEBHOOK_URL"
        """
    }
}