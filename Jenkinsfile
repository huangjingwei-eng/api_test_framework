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

                    set +e
                    pytest -n auto --dist=loadfile --alluredir=allure-results --junitxml=test-results.xml
                    PYTEST_EXIT=$?
                    set -e

                    # 退出码 0（全过）和 1（有失败用例）都算正常执行完；2 以上视为执行异常
                    if [ "$PYTEST_EXIT" -gt 1 ]; then
                        echo "pytest 执行异常，退出码: $PYTEST_EXIT"
                        exit 1
                    fi

                    # 解析 junitxml 统计用例
                    TESTS=$(grep -o 'tests="[0-9]*"' test-results.xml | head -1 | grep -o '[0-9]*')
                    FAILURES=$(grep -o 'failures="[0-9]*"' test-results.xml | head -1 | grep -o '[0-9]*')
                    ERRORS=$(grep -o 'errors="[0-9]*"' test-results.xml | head -1 | grep -o '[0-9]*')
                    SKIPPED=$(grep -o 'skipped="[0-9]*"' test-results.xml | head -1 | grep -o '[0-9]*')

                    PASSED=$((TESTS - FAILURES - ERRORS - SKIPPED))
                    FAILED=$((FAILURES + ERRORS))

                    echo "TOTAL=$TESTS"     > test-summary.txt
                    echo "PASSED=$PASSED"  >> test-summary.txt
                    echo "FAILED=$FAILED"  >> test-summary.txt
                    echo "SKIPPED=$SKIPPED" >> test-summary.txt
                '''
            }
            post {
                always {
                    // 测试失败时 allure-results 仍然有数据，照常生成报告
                    allure includeProperties: false,
                        jdk: '',
                        results: [[path: 'allure-results']]
                        //tool: 'AllurePath'
                    script {
                        // Allure 插件会因失败用例把构建标记为 UNSTABLE，
                        // 按“执行完即成功”的语义提升为 SUCCESS；真正的 FAILURE 不受影响
                        if (currentBuild.result == 'UNSTABLE') {
                            currentBuild.result = 'SUCCESS'
                        }
                    }

                }
            }
        }
    }

    post {
        success {
            script {
                sendFeishuNotify(true)
            }
        }
        unstable {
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

    // 读取用例统计，文件不存在时给默认值
    def total = '0', passed = '0', failed = '0'
    try {
        def summary = readFile('test-summary.txt')
        summary.readLines().each { line ->
            if (line.startsWith('TOTAL='))  total  = line.substring(6)
            if (line.startsWith('PASSED=')) passed = line.substring(7)
            if (line.startsWith('FAILED=')) failed = line.substring(7)
        }
    } catch (Exception ignored) { }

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
                        "content": "**任务**: ${jobName}\\n**构建状态**: ${status}\\n**构建号**: #${buildNum}\\n**用例总数**: ${total}\\n**通过**: ${passed} ✅\\n**失败**: ${failed} ❌"
                    },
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



// def sendFeishuNotify(boolean success) {
//     def jobName   = env.JOB_NAME
//     def buildNum  = env.BUILD_NUMBER
//     def reportUrl = "${BUILD_URL}allure/"
//     def status    = success ? '成功' : '失败'
//     def color     = success ? 'green' : 'red'

//     // 关键：关键词“编号”已嵌入 header.title.content 中
//     def cardJson = """
//     {
//         "msg_type": "interactive",
//         "card": {
//             "schema": "2.0",
//             "header": {
//                 "title": {
//                     "tag": "plain_text",
//                     "content": "Jenkins 构建${status}通知 · 编号 #${buildNum}"
//                 },
//                 "template": "${color}"
//             },
//             "body": {
//                 "elements": [
//                     {
//                         "tag": "markdown",
//                         "content": "**任务**: ${jobName}\\n**状态**: ${status}\\n**构建号**: #${buildNum}"
//                     },
//                     {
//                         "tag": "button",
//                         "text": {
//                             "tag": "plain_text",
//                             "content": "查看 Allure 报告"
//                         },
//                         "type": "primary",
//                         "url": "${reportUrl}"
//                     }
//                 ]
//             }
//         }
//     }
//     """
//     withCredentials([string(credentialsId: 'FEISHU_WEBHOOK_URL', variable: 'WEBHOOK_URL')]) {
//         sh """
//             curl -s -X POST \\
//               -H 'Content-Type: application/json' \\
//               -d '${cardJson}' \\
//               "\$WEBHOOK_URL"
//         """
//     }
// }