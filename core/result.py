#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2023/9/21 10:14
# @Author  : weihang
# @File    : result.py
# @Desc    : 结果写入 Excel 工具函数
"""结果写入 Excel 工具函数模块。

提供将测试结果写入 Excel 文件的功能，支持去重和颜色标记。
"""

import os
from utils.common import gettime, setup_logging
from io_handler.excel import Excel

logger = setup_logging(log_file_path="log/result.log", logger_name="result")


def _build_write_ops(rowx_colx2value, bkgcolor):
    """将按行分组的列值字典转换为 write_ops 列表，合并连续列段。

    Args:
        rowx_colx2value: {rowx: {colx: value, ...}, ...}
        bkgcolor: 背景色 RGB 元组

    Returns:
        list: [(rowx, colx, value_list, bkgcolor), ...]
    """
    write_ops = []
    for rowx, tmp in rowx_colx2value.items():
        tmp = sorted(tmp.items(), key=lambda x: x[0])
        tmp_col = tmp[0][0]
        tmp_value = list()
        for i in range(len(tmp)):
            colx, value = tmp[i]
            if i == 0:
                tmp_value.append(value)
            else:
                if colx - tmp[i - 1][0] == 1:
                    tmp_value.append(value)
                elif colx - tmp[i - 1][0] == 0:
                    tmp_value[-1] = value
                else:
                    write_ops.append((rowx, tmp_col, tmp_value, bkgcolor))
                    tmp_col = colx
                    tmp_value = [value]
        write_ops.append((rowx, tmp_col, tmp_value, bkgcolor))
    return write_ops


def result_deal(xls, sheet_index: str, result_list, row: int, head2col: dict, mark: list, only_write=False, isquit=True,
               newpath=None):
    """将测试结果写入 Excel，支持去重和颜色标记。

    Args:
        xls: Excel 对象或路径（字符串时自动创建/关闭 Excel 实例）
        sheet_index: sheet 名称
        result_list: 结果列表 [(row, col, value, bkgcolor), ...]
        row: 行号
        head2col: 表头到列的映射
        mark: 备注列表
        only_write: 是否只写入
        isquit: 是否关闭保存（仅当 xls 为字符串路径时有效）
        newpath: 新路径

    Returns:
        str: 保存的文件路径
    """
    # 向后兼容：字符串路径时创建 Excel 实例，写入后保存关闭
    should_close = False
    if type(xls) == str:
        xls = Excel(xls)
        should_close = True

    if not only_write:
        mark = list(map(lambda x: str(x), mark))
        if mark:
            result_list.append((row, head2col["备注"], "\n".join(mark), None))
            result_list.append((row, head2col["结果"], "Failed", (255, 0, 0)))
        else:
            result_list.append((row, head2col["备注"], None, None))
            result_list.append((row, head2col["结果"], "Pass", (0, 255, 0)))

    # 结果去重
    logger.info("结果去重")
    tmp = list()
    tmp1 = list()
    for a, b, c, d in result_list[::-1]:
        if (a, b, c) in tmp:
            pass
        else:
            tmp.append((a, b, c))
            tmp1.insert(0, (a, b, c, d))
    result_list = tmp1

    # 结果按行优化
    logger.info("结果按行优化")
    rowx_colx2value = dict()
    rowx_colx_red2value = dict()
    for rowx, colx, value, bkgcolor in result_list:
        # 提取每行的全部value
        if rowx in rowx_colx2value:
            rowx_colx2value[rowx][colx] = value
        else:
            rowx_colx2value[rowx] = {colx: value}

        # 提取每行要录入红色的全部value
        if bkgcolor == (255, 0, 0):
            if rowx in rowx_colx_red2value:
                rowx_colx_red2value[rowx][colx] = value
            else:
                rowx_colx_red2value[rowx] = {colx: value}

    # 收集所有写入操作到 write_ops，统一批量写入
    logger.info("非标红数据写入excel")
    write_ops = _build_write_ops(rowx_colx2value, (255, 255, 255))

    logger.info("标红数据写入excel")
    write_ops.extend(_build_write_ops(rowx_colx_red2value, (255, 0, 0)))

    # 统一批量写入
    xls.write_batch(sheet_index=sheet_index, write_ops=write_ops)

    # 仅在字符串路径模式下保存关闭（向后兼容）
    if should_close and isquit:
        if newpath:
            path_save = newpath
        elif xls.is_open:
            path_save = xls.path.replace(".xlsx", f"_{gettime(5)}.xlsx")
        else:
            path_save = xls.path
        logger.info(f"xlsx保存路径：{path_save}")
        xls.save(path_save)
        xls.close()
