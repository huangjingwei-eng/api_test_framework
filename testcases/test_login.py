import pytest
import allure
from common.yaml_util import load_yaml
from common.case_runner import run_case

#加载用例
cases = load_yaml('test_case.yaml')
case_ids = [case['name'] for case in cases]


@allure.feature('功能模块1')
@pytest.mark.parametrize('case',cases,ids=case_ids)
def test_cases(case,api):
    #设置allure报告的测试结果中的标题，不用@allure.title('')是因为装饰器生效时不能动态使用参数，使用dynamic可以动态设置比埃提
    allure.dynamic.title(case['name'])
    run_case(case,api)
