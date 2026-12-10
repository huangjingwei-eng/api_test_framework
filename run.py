import shutil
import subprocess
import pytest
from config.settings import Config


if __name__ == "__main__":
    # 1. 跑测试，生成 allure 原始结果（-n auto 并行执行，需安装 pytest-xdist）
    pytest.main(["-vs", "-n", "auto", "--dist=loadfile",
                 f"--alluredir={Config.ALLURE_RESULT_DIR}", "--clean-alluredir"])
    # 2. 生成并打开 HTML 报告（需要本机装了 allure 命令行）
        # 获取 allure 命令的完整路径（自动处理 .bat/.cmd 后缀）
    allure_cmd = shutil.which("allure")
    if allure_cmd is None:
        raise RuntimeError("未找到 allure 命令，请确认已安装并加入 PATH")
    subprocess.run([allure_cmd, "generate", Config.ALLURE_RESULT_DIR,"-o", f"{Config.REPORT_DIR}/html", "--clean"],check=True)

    # subprocess.run(['allure', 'generate',  Config.ALLURE_RESULT_DIR,'-o', f'{Config.REPORT_DIR}/html', '--clean'],check=True)
    #打开html文件3
    subprocess.run([allure_cmd, 'open',f' {Config.REPORT_DIR}/html'],check=True)
