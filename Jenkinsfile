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
                    . venv/bin/activate
                    pip install --upgrade pip -q
                '''
            }
        }

        stage('Install Dependencies') {
            steps {
                sh '''
                    cd "$WORKSPACE"
                    . venv/bin/activate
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
                    . venv/bin/activate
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
    def reportUrl = "${BUILD_URL}allure/"
    def status    = success ? '成功' : '失败'
    def color     = success ? 'green' : 'red'

    // 关键：关键词“编号”已嵌入 header.title.content 中
    def cardJson = """
    {
        "msg_type": "interactive",
        "card": {
            "schema": "2.0",
            "header": {
                "title": {
                    "tag": "plain_text",
                    "content": "Jenkins 构建${status}通知 · 编号 #${buildNum}"
                },
                "template": "${color}"
            },
            "body": {
                "elements": [
                    {
                        "tag": "markdown",
                        "content": "**任务**: ${jobName}\\n**状态**: ${status}\\n**构建号**: #${buildNum}"
                    },
                    {
                        "tag": "action",
                        "actions": [
                            {
                                "tag": "button",
                                "text": {
                                    "tag": "plain_text",
                                    "content": "查看 Allure 报告"
                                },
                                "type": "primary",
                                "url": "${reportUrl}"
                            }
                        ]
                    }
                ]
            }
        }
    }
    """

    withCredentials([string(credentialsId: 'FEISHU_WEBHOOK_URL', variable: 'WEBHOOK_URL')]) {
        sh """
            curl -s -X POST \\
              -H 'Content-Type: application/json' \\
              -d '${cardJson}' \\
              "\$WEBHOOK_URL"
        """
    }
}