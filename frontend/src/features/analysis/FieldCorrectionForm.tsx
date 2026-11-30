import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Alert, Form, Input, Modal, Switch, Typography, message } from "antd";
import { api, ApiError } from "../../shared/api/client";
import type { AnalysisField } from "../../shared/api/types";
import { queryKeys } from "../../app/queryClient";

export function FieldCorrectionForm({
  analysisId,
  field,
  onClose,
}: {
  analysisId: string;
  field: AnalysisField | null;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [apply, setApply] = useState(false);
  const [form] = Form.useForm();

  const mutation = useMutation({
    mutationFn: (values: {
      new_value: string;
      reason?: string;
      apply_to_requirement_id?: string;
      expected_requirement_version?: string;
    }) =>
      api.correctField(analysisId, {
        extracted_field_id: field!.extracted_field_id,
        new_value: parseValue(values.new_value),
        reason: values.reason,
        apply_to_requirement_id: apply ? values.apply_to_requirement_id : undefined,
        expected_requirement_version: apply ? Number(values.expected_requirement_version) : undefined,
      }),
    onSuccess: () => {
      message.success("纠正已记录；原解析未被覆盖");
      void queryClient.invalidateQueries({ queryKey: queryKeys.analysis(field!.extracted_field_id) });
      void queryClient.invalidateQueries({ queryKey: ["analysis"] });
      void queryClient.invalidateQueries({ queryKey: ["requirements"] });
      onClose();
    },
    onError: (error: Error) => {
      if (error instanceof ApiError && error.code === "VERSION_CONFLICT") {
        message.error("需求版本已变化（409），请重新核对后再应用纠正");
        return;
      }
      message.error(error.message);
    },
  });

  return (
    <Modal
      title={field ? `纠正字段：${field.label_zh ?? field.field_code}` : "纠正字段"}
      open={Boolean(field)}
      onCancel={onClose}
      onOk={() => form.submit()}
      okText="保存纠正"
      cancelText="取消"
      destroyOnHidden
    >
      {field ? (
        <>
          <Typography.Paragraph type="secondary">
            原文片段：“{field.raw_text}” · 置信 {field.confidence_level} · 状态 {field.field_status}
          </Typography.Paragraph>
          <Form
            form={form}
            layout="vertical"
            initialValues={{ new_value: String(field.normalized_value ?? "") }}
            onFinish={(values) => mutation.mutate(values)}
          >
            <Form.Item name="new_value" label="新值" rules={[{ required: true, message: "请输入新值" }]}>
              <Input />
            </Form.Item>
            <Form.Item name="reason" label="纠正原因">
              <Input.TextArea rows={2} maxLength={500} />
            </Form.Item>
            <Form.Item label="同时应用到需求（可选）">
              <Switch checked={apply} onChange={setApply} />
            </Form.Item>
            {apply ? (
              <>
                <Form.Item
                  name="apply_to_requirement_id"
                  label="需求 ID"
                  rules={[{ required: true, message: "请输入需求 ID" }]}
                >
                  <Input />
                </Form.Item>
                <Form.Item
                  name="expected_requirement_version"
                  label="期望需求版本（版本不匹配返回 409）"
                  rules={[{ required: true, message: "请输入期望版本" }]}
                >
                  <Input type="number" />
                </Form.Item>
                <Alert
                  type="info"
                  showIcon
                  message="应用纠正会创建新的需求版本，不会创建确认记录。"
                />
              </>
            ) : null}
          </Form>
        </>
      ) : null}
    </Modal>
  );
}

function parseValue(raw: string): unknown {
  const trimmed = raw.trim();
  if (/^-?\d+$/.test(trimmed)) return Number.parseInt(trimmed, 10);
  if (/^-?\d+\.\d+$/.test(trimmed)) return Number.parseFloat(trimmed);
  if (trimmed === "true") return true;
  if (trimmed === "false") return false;
  if (trimmed.startsWith("{") || trimmed.startsWith("[")) {
    try {
      return JSON.parse(trimmed);
    } catch {
      return raw;
    }
  }
  return raw;
}
